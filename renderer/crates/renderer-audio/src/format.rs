//! Audio format and metadata types.
//!
//! This module defines the core data types for audio processing:
//!
//! - [`AudioFormat`] — PCM format description (sample rate, channels, bit depth)
//! - [`AudioMetadata`] — Metadata extracted from probing audio files
//! - [`TimeRange`] — Time range for trimming operations
//! - [`GainSpec`] — Volume gain specification
//! - [`DuckConfig`] — Ducking configuration
//! - [`FadeSpec`] — Fade-in/fade-out specification
//! - [`AudioTrackType`] — AITL audio track type
//!
//! # Architecture
//!
//! - **No `unsafe`, no `unwrap()` in production code**
//! - Types are pure data containers with no side effects
//! - All types implement `Debug`, `Clone`, and relevant traits

use serde::{Deserialize, Serialize};

/// Describes the PCM format of decoded audio buffers.
///
/// All audio within the mixer pipeline uses the same format so that
/// FFmpeg `amix` and `sidechaincompress` can operate on raw buffers.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct AudioFormat {
    /// Sample rate in Hz (e.g., 44100).
    pub sample_rate: u32,
    /// Number of audio channels (e.g., 2 for stereo).
    pub channels: u32,
    /// Bits per sample (always 32 for `f32le`).
    pub bit_depth: u32,
}

impl Default for AudioFormat {
    fn default() -> Self {
        Self {
            sample_rate: 44100,
            channels: 2,
            bit_depth: 32,
        }
    }
}

/// Audio metadata extracted from probing.
///
/// Contains the essential information about an audio file's format
/// and duration, used for validation and processing decisions.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AudioMetadata {
    /// Duration in seconds.
    pub duration_secs: f64,
    /// Sample rate in Hz.
    pub sample_rate: u32,
    /// Number of channels.
    pub channels: u32,
    /// Audio codec name (e.g., "aac", "mp3", "pcm_f32le").
    pub codec: String,
    /// Bit rate in bits per second (if available).
    pub bit_rate: Option<u64>,
}

impl AudioMetadata {
    /// Returns the total number of samples per channel.
    #[must_use]
    pub fn total_samples(&self) -> u64 {
        (self.duration_secs * self.sample_rate as f64).round() as u64
    }

    /// Returns the total number of interleaved samples.
    #[must_use]
    pub fn total_interleaved_samples(&self) -> u64 {
        self.total_samples() * self.channels as u64
    }

    /// Returns the total size in bytes (for f32le format).
    #[must_use]
    pub fn total_bytes(&self) -> u64 {
        self.total_interleaved_samples() * 4 // 4 bytes per f32 sample
    }
}

/// Time range for trimming/concatenation.
///
/// Both `start_secs` and `end_secs` are in seconds.
/// `start_secs` must be less than `end_secs`.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct TimeRange {
    /// Start time in seconds (inclusive).
    pub start_secs: f64,
    /// End time in seconds (exclusive).
    pub end_secs: f64,
}

impl TimeRange {
    /// Creates a new time range.
    ///
    /// # Errors
    ///
    /// Returns `Err` if `start >= end` or if values are negative or non-finite.
    pub fn new(start_secs: f64, end_secs: f64) -> Result<Self, String> {
        if !start_secs.is_finite() || !end_secs.is_finite() {
            return Err("Time range values must be finite".into());
        }
        if start_secs < 0.0 {
            return Err(format!("start_secs ({start_secs}) must be >= 0"));
        }
        if end_secs < 0.0 {
            return Err(format!("end_secs ({end_secs}) must be >= 0"));
        }
        if start_secs >= end_secs {
            return Err(format!(
                "start_secs ({start_secs}) must be < end_secs ({end_secs})"
            ));
        }
        Ok(Self {
            start_secs,
            end_secs,
        })
    }

    /// Returns the duration of this time range in seconds.
    #[must_use]
    pub fn duration_secs(&self) -> f64 {
        self.end_secs - self.start_secs
    }
}

/// Volume gain specification.
///
/// Used to apply volume adjustment to audio files.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct GainSpec {
    /// Gain in dB (e.g., -6.0 for 50% reduction, 0.0 for no change).
    pub gain_db: f64,
}

impl GainSpec {
    /// Creates a new gain specification.
    ///
    /// # Errors
    ///
    /// Returns `Err` if `gain_db` is not finite.
    pub fn new(gain_db: f64) -> Result<Self, String> {
        if !gain_db.is_finite() {
            return Err("gain_db must be finite".into());
        }
        Ok(Self { gain_db })
    }

    /// Returns the linear gain multiplier.
    ///
    /// `gain_db = 0.0` → `1.0` (no change)
    /// `gain_db = -6.0` → `~0.5` (50% reduction)
    /// `gain_db = 6.0` → `~2.0` (100% increase)
    #[must_use]
    pub fn linear(&self) -> f64 {
        10.0_f64.powf(self.gain_db / 20.0)
    }
}

/// Ducking configuration per AITL spec.
///
/// Defines how a music track should be ducked (reduced in volume)
/// when narration is present.
#[derive(Debug, Clone)]
pub struct DuckConfig {
    /// ID of the sidechain source (narration clip).
    pub sidechain_source_id: String,
    /// Reduction in dB (default: -15.0).
    pub reduction_db: f64,
    /// Attack time in milliseconds (default: 50).
    pub attack_ms: f64,
    /// Release time in milliseconds (default: 200).
    pub release_ms: f64,
    /// Compression threshold in dB (default: -20.0).
    pub threshold_db: f64,
}

impl Default for DuckConfig {
    fn default() -> Self {
        Self {
            sidechain_source_id: String::new(),
            reduction_db: -15.0,
            attack_ms: 50.0,
            release_ms: 200.0,
            threshold_db: -20.0,
        }
    }
}

/// Fade specification.
///
/// Defines fade-in and fade-out durations for audio processing.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct FadeSpec {
    /// Fade-in duration in seconds (0.0 = no fade-in).
    pub fade_in_secs: f64,
    /// Fade-out duration in seconds (0.0 = no fade-out).
    pub fade_out_secs: f64,
}

impl FadeSpec {
    /// Creates a new fade specification.
    ///
    /// # Errors
    ///
    /// Returns `Err` if durations are negative or non-finite.
    pub fn new(fade_in_secs: f64, fade_out_secs: f64) -> Result<Self, String> {
        if !fade_in_secs.is_finite() {
            return Err("fade_in_secs must be finite".into());
        }
        if !fade_out_secs.is_finite() {
            return Err("fade_out_secs must be finite".into());
        }
        if fade_in_secs < 0.0 {
            return Err(format!("fade_in_secs ({fade_in_secs}) must be >= 0"));
        }
        if fade_out_secs < 0.0 {
            return Err(format!("fade_out_secs ({fade_out_secs}) must be >= 0"));
        }
        Ok(Self {
            fade_in_secs,
            fade_out_secs,
        })
    }

    /// Returns `true` if no fade is requested.
    #[must_use]
    pub fn is_noop(&self) -> bool {
        self.fade_in_secs <= 0.0 && self.fade_out_secs <= 0.0
    }
}

/// Audio track type for AITL processing.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum AudioTrackType {
    /// Voice-over narration.
    Narration,
    /// Background music.
    Music,
    /// Sound effects.
    Sfx,
}

impl AudioTrackType {
    /// Returns the string representation of the track type.
    #[must_use]
    pub fn as_str(&self) -> &'static str {
        match self {
            Self::Narration => "narration",
            Self::Music => "music",
            Self::Sfx => "sfx",
        }
    }

    /// Parses a string into an AudioTrackType.
    ///
    /// # Errors
    ///
    /// Returns `Err` if the string is not a valid track type.
    pub fn parse(s: &str) -> Result<Self, String> {
        match s.to_lowercase().as_str() {
            "narration" => Ok(Self::Narration),
            "music" => Ok(Self::Music),
            "sfx" => Ok(Self::Sfx),
            _ => Err(format!("Invalid audio track type: {s}")),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // ---------------------------------------------------------------
    // Architecture compliance tests
    // ---------------------------------------------------------------

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("format.rs");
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
                "format.rs line {i}: unsafe in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("format.rs");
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
                "format.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("format.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "format.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_fixme_in_production_code() {
        let source = include_str!("format.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("FIXME"),
            "format.rs must not contain FIXME in production code"
        );
    }

    // ---------------------------------------------------------------
    // AudioFormat tests
    // ---------------------------------------------------------------

    #[test]
    fn audio_format_default() {
        let f = AudioFormat::default();
        assert_eq!(f.sample_rate, 44100);
        assert_eq!(f.channels, 2);
        assert_eq!(f.bit_depth, 32);
    }

    #[test]
    fn audio_format_custom() {
        let f = AudioFormat {
            sample_rate: 48000,
            channels: 1,
            bit_depth: 16,
        };
        assert_eq!(f.sample_rate, 48000);
        assert_eq!(f.channels, 1);
        assert_eq!(f.bit_depth, 16);
    }

    #[test]
    fn audio_format_debug() {
        let f = AudioFormat::default();
        let debug = format!("{f:?}");
        assert!(debug.contains("44100"));
        assert!(debug.contains("channels: 2"));
    }

    #[test]
    fn audio_format_clone() {
        let f = AudioFormat::default();
        let f2 = f;
        assert_eq!(f, f2);
    }

    #[test]
    fn audio_format_partial_eq() {
        let a = AudioFormat::default();
        let b = AudioFormat::default();
        assert_eq!(a, b);

        let c = AudioFormat {
            sample_rate: 48000,
            ..AudioFormat::default()
        };
        assert_ne!(a, c);
    }

    #[test]
    fn audio_format_serialize_roundtrip() {
        let f = AudioFormat::default();
        let json = serde_json::to_string(&f).expect("serialize");
        let parsed: AudioFormat = serde_json::from_str(&json).expect("deserialize");
        assert_eq!(f, parsed);
    }

    // ---------------------------------------------------------------
    // AudioMetadata tests
    // ---------------------------------------------------------------

    #[test]
    fn audio_metadata_creation() {
        let m = AudioMetadata {
            duration_secs: 30.0,
            sample_rate: 44100,
            channels: 2,
            codec: "aac".into(),
            bit_rate: Some(192000),
        };
        assert_eq!(m.duration_secs, 30.0);
        assert_eq!(m.sample_rate, 44100);
        assert_eq!(m.channels, 2);
        assert_eq!(m.codec, "aac");
        assert_eq!(m.bit_rate, Some(192000));
    }

    #[test]
    fn audio_metadata_total_samples() {
        let m = AudioMetadata {
            duration_secs: 1.0,
            sample_rate: 44100,
            channels: 2,
            codec: "pcm_f32le".into(),
            bit_rate: None,
        };
        assert_eq!(m.total_samples(), 44100);
    }

    #[test]
    fn audio_metadata_total_interleaved_samples() {
        let m = AudioMetadata {
            duration_secs: 1.0,
            sample_rate: 44100,
            channels: 2,
            codec: "pcm_f32le".into(),
            bit_rate: None,
        };
        assert_eq!(m.total_interleaved_samples(), 88200);
    }

    #[test]
    fn audio_metadata_total_bytes() {
        let m = AudioMetadata {
            duration_secs: 1.0,
            sample_rate: 44100,
            channels: 2,
            codec: "pcm_f32le".into(),
            bit_rate: None,
        };
        assert_eq!(m.total_bytes(), 352800); // 88200 * 4 bytes
    }

    #[test]
    fn audio_metadata_serialize_roundtrip() {
        let m = AudioMetadata {
            duration_secs: 30.5,
            sample_rate: 48000,
            channels: 6,
            codec: "pcm_f32le".into(),
            bit_rate: None,
        };
        let json = serde_json::to_string(&m).expect("serialize");
        let parsed: AudioMetadata = serde_json::from_str(&json).expect("deserialize");
        assert_eq!(m.duration_secs, parsed.duration_secs);
        assert_eq!(m.sample_rate, parsed.sample_rate);
        assert_eq!(m.channels, parsed.channels);
        assert_eq!(m.codec, parsed.codec);
    }

    #[test]
    fn audio_metadata_debug() {
        let m = AudioMetadata {
            duration_secs: 30.0,
            sample_rate: 44100,
            channels: 2,
            codec: "aac".into(),
            bit_rate: Some(192000),
        };
        let debug = format!("{m:?}");
        assert!(debug.contains("AudioMetadata"));
        assert!(debug.contains("30.0"));
    }

    // ---------------------------------------------------------------
    // TimeRange tests
    // ---------------------------------------------------------------

    #[test]
    fn time_range_creation() {
        let tr = TimeRange::new(0.0, 10.0).expect("valid range");
        assert_eq!(tr.start_secs, 0.0);
        assert_eq!(tr.end_secs, 10.0);
    }

    #[test]
    fn time_range_duration() {
        let tr = TimeRange::new(5.0, 15.0).expect("valid range");
        assert_eq!(tr.duration_secs(), 10.0);
    }

    #[test]
    fn time_range_invalid_start_equals_end() {
        let result = TimeRange::new(5.0, 5.0);
        assert!(result.is_err());
    }

    #[test]
    fn time_range_invalid_start_greater_than_end() {
        let result = TimeRange::new(10.0, 5.0);
        assert!(result.is_err());
    }

    #[test]
    fn time_range_invalid_negative_start() {
        let result = TimeRange::new(-1.0, 10.0);
        assert!(result.is_err());
    }

    #[test]
    fn time_range_invalid_negative_end() {
        let result = TimeRange::new(0.0, -1.0);
        assert!(result.is_err());
    }

    #[test]
    fn time_range_invalid_nan_start() {
        let result = TimeRange::new(f64::NAN, 10.0);
        assert!(result.is_err());
    }

    #[test]
    fn time_range_invalid_infinite_end() {
        let result = TimeRange::new(0.0, f64::INFINITY);
        assert!(result.is_err());
    }

    #[test]
    fn time_range_clone() {
        let tr = TimeRange::new(0.0, 10.0).expect("valid range");
        let tr2 = tr;
        assert_eq!(tr, tr2);
    }

    #[test]
    fn time_range_debug() {
        let tr = TimeRange::new(0.0, 10.0).expect("valid range");
        let debug = format!("{tr:?}");
        assert!(debug.contains("TimeRange"));
    }

    // ---------------------------------------------------------------
    // GainSpec tests
    // ---------------------------------------------------------------

    #[test]
    fn gain_spec_creation() {
        let g = GainSpec::new(-6.0).expect("valid gain");
        assert_eq!(g.gain_db, -6.0);
    }

    #[test]
    fn gain_spec_linear_zero_db() {
        let g = GainSpec::new(0.0).expect("valid gain");
        let linear = g.linear();
        assert!((linear - 1.0).abs() < 0.001);
    }

    #[test]
    fn gain_spec_linear_negative_db() {
        let g = GainSpec::new(-6.0).expect("valid gain");
        let linear = g.linear();
        // -6dB ≈ 0.5 (50% reduction)
        assert!((linear - 0.5).abs() < 0.01);
    }

    #[test]
    fn gain_spec_linear_positive_db() {
        let g = GainSpec::new(6.0).expect("valid gain");
        let linear = g.linear();
        // +6dB ≈ 2.0 (100% increase)
        assert!((linear - 2.0).abs() < 0.01);
    }

    #[test]
    fn gain_spec_invalid_nan() {
        let result = GainSpec::new(f64::NAN);
        assert!(result.is_err());
    }

    #[test]
    fn gain_spec_invalid_infinite() {
        let result = GainSpec::new(f64::INFINITY);
        assert!(result.is_err());
    }

    #[test]
    fn gain_spec_debug() {
        let g = GainSpec::new(-6.0).expect("valid gain");
        let debug = format!("{g:?}");
        assert!(debug.contains("GainSpec"));
    }

    // ---------------------------------------------------------------
    // DuckConfig tests
    // ---------------------------------------------------------------

    #[test]
    fn duck_config_default() {
        let dc = DuckConfig::default();
        assert_eq!(dc.reduction_db, -15.0);
        assert_eq!(dc.attack_ms, 50.0);
        assert_eq!(dc.release_ms, 200.0);
        assert_eq!(dc.threshold_db, -20.0);
    }

    #[test]
    fn duck_config_custom() {
        let dc = DuckConfig {
            sidechain_source_id: "narration-001".into(),
            reduction_db: -20.0,
            attack_ms: 100.0,
            release_ms: 300.0,
            threshold_db: -25.0,
        };
        assert_eq!(dc.sidechain_source_id, "narration-001");
        assert_eq!(dc.reduction_db, -20.0);
    }

    #[test]
    fn duck_config_debug() {
        let dc = DuckConfig::default();
        let debug = format!("{dc:?}");
        assert!(debug.contains("DuckConfig"));
    }

    // ---------------------------------------------------------------
    // FadeSpec tests
    // ---------------------------------------------------------------

    #[test]
    fn fade_spec_creation() {
        let fs = FadeSpec::new(1.0, 2.0).expect("valid fade");
        assert_eq!(fs.fade_in_secs, 1.0);
        assert_eq!(fs.fade_out_secs, 2.0);
    }

    #[test]
    fn fade_spec_is_noop() {
        let fs = FadeSpec::new(0.0, 0.0).expect("valid fade");
        assert!(fs.is_noop());
    }

    #[test]
    fn fade_spec_is_noop_with_fade_in() {
        let fs = FadeSpec::new(1.0, 0.0).expect("valid fade");
        assert!(!fs.is_noop());
    }

    #[test]
    fn fade_spec_is_noop_with_fade_out() {
        let fs = FadeSpec::new(0.0, 2.0).expect("valid fade");
        assert!(!fs.is_noop());
    }

    #[test]
    fn fade_spec_invalid_negative_fade_in() {
        let result = FadeSpec::new(-1.0, 2.0);
        assert!(result.is_err());
    }

    #[test]
    fn fade_spec_invalid_negative_fade_out() {
        let result = FadeSpec::new(1.0, -2.0);
        assert!(result.is_err());
    }

    #[test]
    fn fade_spec_invalid_nan() {
        let result = FadeSpec::new(f64::NAN, 2.0);
        assert!(result.is_err());
    }

    #[test]
    fn fade_spec_debug() {
        let fs = FadeSpec::new(1.0, 2.0).expect("valid fade");
        let debug = format!("{fs:?}");
        assert!(debug.contains("FadeSpec"));
    }

    // ---------------------------------------------------------------
    // AudioTrackType tests
    // ---------------------------------------------------------------

    #[test]
    fn audio_track_type_as_str() {
        assert_eq!(AudioTrackType::Narration.as_str(), "narration");
        assert_eq!(AudioTrackType::Music.as_str(), "music");
        assert_eq!(AudioTrackType::Sfx.as_str(), "sfx");
    }

    #[test]
    fn audio_track_type_parse() {
        assert_eq!(
            AudioTrackType::parse("narration").expect("valid"),
            AudioTrackType::Narration
        );
        assert_eq!(
            AudioTrackType::parse("music").expect("valid"),
            AudioTrackType::Music
        );
        assert_eq!(
            AudioTrackType::parse("sfx").expect("valid"),
            AudioTrackType::Sfx
        );
    }

    #[test]
    fn audio_track_type_parse_case_insensitive() {
        assert_eq!(
            AudioTrackType::parse("Narration").expect("valid"),
            AudioTrackType::Narration
        );
        assert_eq!(
            AudioTrackType::parse("MUSIC").expect("valid"),
            AudioTrackType::Music
        );
    }

    #[test]
    fn audio_track_type_parse_invalid() {
        let result = AudioTrackType::parse("invalid");
        assert!(result.is_err());
    }

    #[test]
    fn audio_track_type_debug() {
        let debug = format!("{:?}", AudioTrackType::Narration);
        assert!(debug.contains("Narration"));
    }
}
