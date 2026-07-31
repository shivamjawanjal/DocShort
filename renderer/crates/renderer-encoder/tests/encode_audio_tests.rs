//! Audio encoding integration tests.
//!
//! Tests encoding of synthetic PCM audio into various audio codecs
//! using real FFmpeg execution. Verifies output with ffprobe.
//!
//! All tests skip gracefully if FFmpeg or the required encoder
//! is not available on the system.

mod common;

use renderer_encoder::audio_enc::{encode_audio, AudioConfig, AudioEncoder};
use renderer_encoder::codec::AudioCodec;

use common::{
    assert_file_exists_and_non_empty, create_test_dir, generate_silence_pcm, generate_sine_pcm,
    probe, require_audio_encoder,
};

// ---------------------------------------------------------------------------
// AAC Tests
// ---------------------------------------------------------------------------

#[test]
fn aac_encode_silence() {
    require_audio_encoder(AudioCodec::AAC).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("aac_silence.m4a");

    let config = AudioConfig {
        codec: AudioCodec::AAC,
        sample_rate: 44100,
        channels: 2,
        bitrate: 192_000,
    };
    let pcm = generate_silence_pcm(1.0, 44100, 2);

    let bytes = encode_audio(&pcm, &out, &config).unwrap();
    assert!(bytes > 0);
    assert_file_exists_and_non_empty(&out, "aac silence");

    let result = probe(&out);
    assert_eq!(result.audio_codec.as_deref(), Some("aac"));
    assert!(
        result.duration_secs.is_some(),
        "aac silence: duration should be present"
    );
    let dur = result.duration_secs.unwrap();
    assert!(
        (dur - 1.0).abs() < 0.1,
        "aac silence: duration should be ~1.0s, got {dur}"
    );
}

#[test]
fn aac_encode_sine_wave() {
    require_audio_encoder(AudioCodec::AAC).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("aac_sine.m4a");

    let config = AudioConfig {
        codec: AudioCodec::AAC,
        sample_rate: 44100,
        channels: 2,
        bitrate: 192_000,
    };
    let pcm = generate_sine_pcm(2.0, 44100, 2, 440.0);

    let bytes = encode_audio(&pcm, &out, &config).unwrap();
    assert!(bytes > 0);
    assert_file_exists_and_non_empty(&out, "aac sine");

    let result = probe(&out);
    assert_eq!(result.audio_codec.as_deref(), Some("aac"));
    let dur = result.duration_secs.unwrap();
    assert!(
        (dur - 2.0).abs() < 0.1,
        "aac sine: duration should be ~2.0s, got {dur}"
    );
}

#[test]
fn aac_encode_mono() {
    require_audio_encoder(AudioCodec::AAC).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("aac_mono.m4a");

    let config = AudioConfig {
        codec: AudioCodec::AAC,
        sample_rate: 44100,
        channels: 1,
        bitrate: 128_000,
    };
    let pcm = generate_silence_pcm(1.0, 44100, 1);

    encode_audio(&pcm, &out, &config).unwrap();
    assert_file_exists_and_non_empty(&out, "aac mono");

    let result = probe(&out);
    assert_eq!(result.audio_codec.as_deref(), Some("aac"));
}

#[test]
fn aac_encode_48khz() {
    require_audio_encoder(AudioCodec::AAC).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("aac_48k.m4a");

    let config = AudioConfig {
        codec: AudioCodec::AAC,
        sample_rate: 48000,
        channels: 2,
        bitrate: 256_000,
    };
    let pcm = generate_silence_pcm(1.0, 48000, 2);

    encode_audio(&pcm, &out, &config).unwrap();
    assert_file_exists_and_non_empty(&out, "aac 48kHz");
}

// ---------------------------------------------------------------------------
// Opus Tests
// ---------------------------------------------------------------------------

#[test]
fn opus_encode_silence() {
    require_audio_encoder(AudioCodec::Opus).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("opus_silence.ogg");

    let config = AudioConfig {
        codec: AudioCodec::Opus,
        sample_rate: 48000,
        channels: 2,
        bitrate: 128_000,
    };
    let pcm = generate_silence_pcm(1.0, 48000, 2);

    let bytes = encode_audio(&pcm, &out, &config).unwrap();
    assert!(bytes > 0);
    assert_file_exists_and_non_empty(&out, "opus silence");

    let result = probe(&out);
    assert_eq!(result.audio_codec.as_deref(), Some("opus"));
    let dur = result.duration_secs.unwrap();
    assert!(
        (dur - 1.0).abs() < 0.1,
        "opus silence: duration should be ~1.0s, got {dur}"
    );
}

#[test]
fn opus_encode_sine_wave() {
    require_audio_encoder(AudioCodec::Opus).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("opus_sine.ogg");

    let config = AudioConfig {
        codec: AudioCodec::Opus,
        sample_rate: 48000,
        channels: 2,
        bitrate: 128_000,
    };
    let pcm = generate_sine_pcm(2.0, 48000, 2, 440.0);

    let bytes = encode_audio(&pcm, &out, &config).unwrap();
    assert!(bytes > 0);
    assert_file_exists_and_non_empty(&out, "opus sine");

    let result = probe(&out);
    assert_eq!(result.audio_codec.as_deref(), Some("opus"));
    let dur = result.duration_secs.unwrap();
    assert!(
        (dur - 2.0).abs() < 0.1,
        "opus sine: duration should be ~2.0s, got {dur}"
    );
}

// ---------------------------------------------------------------------------
// Streaming Encoder Tests (AudioEncoder API)
// ---------------------------------------------------------------------------

#[test]
fn aac_streaming_encoder() {
    require_audio_encoder(AudioCodec::AAC).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("aac_streaming.m4a");

    let config = AudioConfig {
        codec: AudioCodec::AAC,
        sample_rate: 44100,
        channels: 2,
        bitrate: 192_000,
    };

    let mut encoder = AudioEncoder::new(&config, out.to_str().unwrap()).unwrap();

    // Write in chunks
    let chunk_size = 44100 * 2 * 4 / 10; // 0.1 second chunks
    let total_pcm = generate_silence_pcm(1.0, 44100, 2);
    for chunk in total_pcm.chunks(chunk_size) {
        encoder.write_audio(chunk).unwrap();
    }

    let bytes = encoder.finish().unwrap();
    assert!(bytes > 0);
    assert_file_exists_and_non_empty(&out, "aac streaming");
}

#[test]
fn opus_streaming_encoder() {
    require_audio_encoder(AudioCodec::Opus).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("opus_streaming.ogg");

    let config = AudioConfig {
        codec: AudioCodec::Opus,
        sample_rate: 48000,
        channels: 2,
        bitrate: 128_000,
    };

    let mut encoder = AudioEncoder::new(&config, out.to_str().unwrap()).unwrap();

    let chunk_size = 48000 * 2 * 4 / 10; // 0.1 second chunks
    let total_pcm = generate_silence_pcm(1.0, 48000, 2);
    for chunk in total_pcm.chunks(chunk_size) {
        encoder.write_audio(chunk).unwrap();
    }

    let bytes = encoder.finish().unwrap();
    assert!(bytes > 0);
    assert_file_exists_and_non_empty(&out, "opus streaming");
}

// ---------------------------------------------------------------------------
// Error Handling Tests
// ---------------------------------------------------------------------------

#[test]
fn encode_audio_empty_data_produces_empty_or_fails() {
    require_audio_encoder(AudioCodec::AAC).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("aac_empty.m4a");

    let config = AudioConfig::default();
    let result = encode_audio(&[], &out, &config);

    if let Ok(bytes) = result {
        assert_eq!(bytes, 0);
    }
}

#[test]
fn audio_encoder_misaligned_data_fails() {
    require_audio_encoder(AudioCodec::AAC).unwrap();
    let dir = create_test_dir().unwrap();
    let out = dir.path().join("aac_misaligned.m4a");

    let config = AudioConfig {
        channels: 2,
        ..AudioConfig::default()
    };
    let mut encoder = AudioEncoder::new(&config, out.to_str().unwrap()).unwrap();

    // Stereo f32le: frame size = 2 * 4 = 8 bytes. 13 is not a multiple.
    let misaligned = [0u8; 13];
    let result = encoder.write_audio(&misaligned);
    assert!(result.is_err());
}
