//! Audio metadata extraction via FFprobe.
//!
//! This module provides the [`probe_audio`] function which extracts
//! metadata from audio files using FFprobe.
//!
//! # Architecture
//!
//! - **No `unsafe`, no `unwrap()` in production code**
//! - Uses FFprobe subprocess (part of FFmpeg suite)
//! - Parses JSON output for structured metadata

use std::path::Path;

use renderer_core::error::RenderError;
use serde_json::Value;
use tracing::debug;

use crate::format::AudioMetadata;

/// Stage identifier for probe errors.
const STAGE: &str = "audio_probe";

/// Probes an audio file and returns its metadata.
///
/// Uses FFprobe to extract duration, sample rate, channels,
/// codec, and bit rate from the audio file.
///
/// # Arguments
///
/// * `path` - Path to the audio file to probe.
///
/// # Errors
///
/// Returns [`RenderError::Ffmpeg`] if FFprobe fails or
/// the output cannot be parsed.
pub fn probe_audio(path: &Path) -> Result<AudioMetadata, RenderError> {
    debug!(path = %path.display(), "Probing audio metadata");

    let output = std::process::Command::new("ffprobe")
        .arg("-v")
        .arg("quiet")
        .arg("-print_format")
        .arg("json")
        .arg("-show_format")
        .arg("-show_streams")
        .arg(path)
        .output()
        .map_err(|e| RenderError::Ffmpeg {
            message: format!("Failed to execute FFprobe: {e}"),
            stage: STAGE.into(),
            exit_code: None,
        })?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(RenderError::Ffmpeg {
            message: format!("FFprobe failed: {stderr}"),
            stage: STAGE.into(),
            exit_code: output.status.code(),
        });
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    parse_ffprobe_output(&stdout)
}

/// Parses FFprobe JSON output into AudioMetadata.
///
/// Extracts:
/// - `format.duration` → `duration_secs`
/// - `streams[0].sample_rate` → `sample_rate`
/// - `streams[0].channels` → `channels`
/// - `streams[0].codec_name` → `codec`
/// - `format.bit_rate` → `bit_rate`
fn parse_ffprobe_output(stdout: &str) -> Result<AudioMetadata, RenderError> {
    let json: Value = serde_json::from_str(stdout).map_err(|e| RenderError::Ffmpeg {
        message: format!("Failed to parse FFprobe JSON: {e}"),
        stage: STAGE.into(),
        exit_code: None,
    })?;

    // Extract duration from format
    let duration_secs = json
        .pointer("/format/duration")
        .and_then(|v| v.as_str())
        .and_then(|s| s.parse::<f64>().ok())
        .ok_or_else(|| RenderError::Ffmpeg {
            message: "Failed to extract duration from FFprobe output".into(),
            stage: STAGE.into(),
            exit_code: None,
        })?;

    // Extract first audio stream
    let streams = json
        .pointer("/streams")
        .and_then(|v| v.as_array())
        .ok_or_else(|| RenderError::Ffmpeg {
            message: "No streams found in FFprobe output".into(),
            stage: STAGE.into(),
            exit_code: None,
        })?;

    let audio_stream = streams
        .iter()
        .find(|s| {
            s.pointer("/codec_type")
                .and_then(|v| v.as_str())
                .map(|t| t == "audio")
                .unwrap_or(false)
        })
        .ok_or_else(|| RenderError::Ffmpeg {
            message: "No audio stream found in FFprobe output".into(),
            stage: STAGE.into(),
            exit_code: None,
        })?;

    // Extract sample rate
    let sample_rate = audio_stream
        .pointer("/sample_rate")
        .and_then(|v| v.as_str())
        .and_then(|s| s.parse::<u32>().ok())
        .ok_or_else(|| RenderError::Ffmpeg {
            message: "Failed to extract sample rate from FFprobe output".into(),
            stage: STAGE.into(),
            exit_code: None,
        })?;

    // Extract channels
    let channels = audio_stream
        .pointer("/channels")
        .and_then(|v| v.as_u64())
        .map(|v| v as u32)
        .ok_or_else(|| RenderError::Ffmpeg {
            message: "Failed to extract channels from FFprobe output".into(),
            stage: STAGE.into(),
            exit_code: None,
        })?;

    // Extract codec name
    let codec = audio_stream
        .pointer("/codec_name")
        .and_then(|v| v.as_str())
        .unwrap_or("unknown")
        .to_string();

    // Extract bit rate (optional)
    let bit_rate = json
        .pointer("/format/bit_rate")
        .and_then(|v| v.as_str())
        .and_then(|s| s.parse::<u64>().ok());

    let metadata = AudioMetadata {
        duration_secs,
        sample_rate,
        channels,
        codec,
        bit_rate,
    };

    debug!(
        duration = metadata.duration_secs,
        sample_rate = metadata.sample_rate,
        channels = metadata.channels,
        codec = %metadata.codec,
        "Audio metadata extracted"
    );

    Ok(metadata)
}

#[cfg(test)]
mod tests {
    use super::*;

    // ---------------------------------------------------------------
    // Architecture compliance tests
    // ---------------------------------------------------------------

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("probe.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.is_empty() {
                continue;
            }
            assert!(
                !trimmed.contains("unsafe "),
                "probe.rs line {i}: unsafe in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("probe.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.is_empty() {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "probe.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("probe.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.is_empty() {
                continue;
            }
            assert!(
                !trimmed.contains(".expect("),
                "probe.rs line {i}: expect() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("probe.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "probe.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_fixme_in_production_code() {
        let source = include_str!("probe.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("FIXME"),
            "probe.rs must not contain FIXME in production code"
        );
    }

    // ---------------------------------------------------------------
    // parse_ffprobe_output tests
    // ---------------------------------------------------------------

    #[test]
    fn parse_valid_ffprobe_output() {
        let json = r#"{
            "format": {
                "duration": "30.5",
                "bit_rate": "192000"
            },
            "streams": [
                {
                    "codec_type": "audio",
                    "codec_name": "aac",
                    "sample_rate": "44100",
                    "channels": 2
                }
            ]
        }"#;

        let metadata = parse_ffprobe_output(json).expect("parse should succeed");
        assert_eq!(metadata.duration_secs, 30.5);
        assert_eq!(metadata.sample_rate, 44100);
        assert_eq!(metadata.channels, 2);
        assert_eq!(metadata.codec, "aac");
        assert_eq!(metadata.bit_rate, Some(192000));
    }

    #[test]
    fn parse_ffprobe_output_no_bit_rate() {
        let json = r#"{
            "format": {
                "duration": "10.0"
            },
            "streams": [
                {
                    "codec_type": "audio",
                    "codec_name": "pcm_f32le",
                    "sample_rate": "48000",
                    "channels": 1
                }
            ]
        }"#;

        let metadata = parse_ffprobe_output(json).expect("parse should succeed");
        assert_eq!(metadata.duration_secs, 10.0);
        assert_eq!(metadata.sample_rate, 48000);
        assert_eq!(metadata.channels, 1);
        assert_eq!(metadata.codec, "pcm_f32le");
        assert_eq!(metadata.bit_rate, None);
    }

    #[test]
    fn parse_ffprobe_output_invalid_json() {
        let result = parse_ffprobe_output("not json");
        assert!(result.is_err());
        match result {
            Err(RenderError::Ffmpeg { message, .. }) => {
                assert!(message.contains("Failed to parse"));
            }
            other => panic!("Expected Ffmpeg error, got {other:?}"),
        }
    }

    #[test]
    fn parse_ffprobe_output_missing_duration() {
        let json = r#"{
            "format": {},
            "streams": [
                {
                    "codec_type": "audio",
                    "sample_rate": "44100",
                    "channels": 2
                }
            ]
        }"#;

        let result = parse_ffprobe_output(json);
        assert!(result.is_err());
    }

    #[test]
    fn parse_ffprobe_output_no_streams() {
        let json = r#"{
            "format": {
                "duration": "10.0"
            },
            "streams": []
        }"#;

        let result = parse_ffprobe_output(json);
        assert!(result.is_err());
    }

    #[test]
    fn parse_ffprobe_output_no_audio_stream() {
        let json = r#"{
            "format": {
                "duration": "10.0"
            },
            "streams": [
                {
                    "codec_type": "video",
                    "codec_name": "h264"
                }
            ]
        }"#;

        let result = parse_ffprobe_output(json);
        assert!(result.is_err());
    }

    #[test]
    fn parse_ffprobe_output_missing_sample_rate() {
        let json = r#"{
            "format": {
                "duration": "10.0"
            },
            "streams": [
                {
                    "codec_type": "audio",
                    "codec_name": "aac",
                    "channels": 2
                }
            ]
        }"#;

        let result = parse_ffprobe_output(json);
        assert!(result.is_err());
    }

    #[test]
    fn parse_ffprobe_output_missing_channels() {
        let json = r#"{
            "format": {
                "duration": "10.0"
            },
            "streams": [
                {
                    "codec_type": "audio",
                    "codec_name": "aac",
                    "sample_rate": "44100"
                }
            ]
        }"#;

        let result = parse_ffprobe_output(json);
        assert!(result.is_err());
    }

    #[test]
    fn parse_ffprobe_output_multiple_streams() {
        let json = r#"{
            "format": {
                "duration": "30.0",
                "bit_rate": "320000"
            },
            "streams": [
                {
                    "codec_type": "video",
                    "codec_name": "h264"
                },
                {
                    "codec_type": "audio",
                    "codec_name": "mp3",
                    "sample_rate": "44100",
                    "channels": 2
                }
            ]
        }"#;

        let metadata = parse_ffprobe_output(json).expect("parse should succeed");
        assert_eq!(metadata.codec, "mp3");
    }
}
