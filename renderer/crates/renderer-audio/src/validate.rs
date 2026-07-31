//! Audio output validation.
//!
//! This module provides validation functions for audio output files.
//!
//! # Architecture
//!
//! - **No `unsafe`, no `unwrap()` in production code**
//! - Validation is deterministic
//! - Uses probe for metadata extraction
//!
//! # Tolerance
//!
//! Duration validation uses ±0.02 seconds tolerance (half a frame at 24fps).
//! This ensures frame-accurate alignment while allowing for FFmpeg's
//! internal processing precision.

use renderer_core::error::RenderError;
use tracing::debug;

use crate::format::AudioMetadata;

/// Stage identifier for validation errors.
const STAGE: &str = "audio_validate";

/// Duration tolerance in seconds (±0.02s = half a frame at 24fps).
const DURATION_TOLERANCE: f64 = 0.02;

/// Validates that audio metadata matches expected duration.
///
/// The actual duration must be within ±0.02 seconds of the expected
/// duration (half a frame at 24fps).
///
/// # Arguments
///
/// * `metadata` - The audio metadata to validate.
/// * `expected_duration_secs` - Expected duration in seconds.
///
/// # Errors
///
/// Returns [`RenderError::Validation`] if the duration is outside tolerance.
pub fn validate_duration(
    metadata: &AudioMetadata,
    expected_duration_secs: f64,
) -> Result<(), RenderError> {
    let diff = (metadata.duration_secs - expected_duration_secs).abs();

    debug!(
        actual = metadata.duration_secs,
        expected = expected_duration_secs,
        diff = diff,
        tolerance = DURATION_TOLERANCE,
        "Validating audio duration"
    );

    if diff > DURATION_TOLERANCE {
        return Err(RenderError::Validation {
            message: format!(
                "Audio duration mismatch: expected {:.3}s, got {:.3}s (diff: {:.3}s, tolerance: {:.3}s)",
                expected_duration_secs, metadata.duration_secs, diff, DURATION_TOLERANCE
            ),
            stage: STAGE.into(),
            path: None,
        });
    }

    Ok(())
}

/// Validates that audio metadata has reasonable values.
///
/// Checks:
/// - Sample rate is positive
/// - Channels is positive
/// - Duration is positive
///
/// # Arguments
///
/// * `metadata` - The audio metadata to validate.
///
/// # Errors
///
/// Returns [`RenderError::Validation`] if any check fails.
pub fn validate_metadata(metadata: &AudioMetadata) -> Result<(), RenderError> {
    if metadata.sample_rate == 0 {
        return Err(RenderError::Validation {
            message: "Sample rate must be positive".into(),
            stage: STAGE.into(),
            path: None,
        });
    }

    if metadata.channels == 0 {
        return Err(RenderError::Validation {
            message: "Channels must be positive".into(),
            stage: STAGE.into(),
            path: None,
        });
    }

    if metadata.duration_secs <= 0.0 {
        return Err(RenderError::Validation {
            message: format!("Duration must be positive, got {}", metadata.duration_secs),
            stage: STAGE.into(),
            path: None,
        });
    }

    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    // ---------------------------------------------------------------
    // Architecture compliance tests
    // ---------------------------------------------------------------

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("validate.rs");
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
                "validate.rs line {i}: unsafe in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("validate.rs");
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
                "validate.rs line {i}: unwrap() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("validate.rs");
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
                "validate.rs line {i}: expect() in production code: {trimmed}"
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("validate.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "validate.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_fixme_in_production_code() {
        let source = include_str!("validate.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("FIXME"),
            "validate.rs must not contain FIXME in production code"
        );
    }

    // ---------------------------------------------------------------
    // validate_duration tests
    // ---------------------------------------------------------------

    #[test]
    fn validate_duration_exact_match() {
        let metadata = AudioMetadata {
            duration_secs: 30.0,
            sample_rate: 44100,
            channels: 2,
            codec: "aac".into(),
            bit_rate: None,
        };
        let result = validate_duration(&metadata, 30.0);
        assert!(result.is_ok());
    }

    #[test]
    fn validate_duration_within_tolerance() {
        let metadata = AudioMetadata {
            duration_secs: 30.01,
            sample_rate: 44100,
            channels: 2,
            codec: "aac".into(),
            bit_rate: None,
        };
        let result = validate_duration(&metadata, 30.0);
        assert!(result.is_ok());
    }

    #[test]
    fn validate_duration_negative_within_tolerance() {
        let metadata = AudioMetadata {
            duration_secs: 29.99,
            sample_rate: 44100,
            channels: 2,
            codec: "aac".into(),
            bit_rate: None,
        };
        let result = validate_duration(&metadata, 30.0);
        assert!(result.is_ok());
    }

    #[test]
    fn validate_duration_outside_tolerance() {
        let metadata = AudioMetadata {
            duration_secs: 30.05,
            sample_rate: 44100,
            channels: 2,
            codec: "aac".into(),
            bit_rate: None,
        };
        let result = validate_duration(&metadata, 30.0);
        assert!(result.is_err());
        match result {
            Err(RenderError::Validation { message, .. }) => {
                assert!(message.contains("mismatch"));
                assert!(message.contains("30.050"));
            }
            other => panic!("Expected Validation error, got {other:?}"),
        }
    }

    #[test]
    fn validate_duration_negative_outside_tolerance() {
        let metadata = AudioMetadata {
            duration_secs: 29.9,
            sample_rate: 44100,
            channels: 2,
            codec: "aac".into(),
            bit_rate: None,
        };
        let result = validate_duration(&metadata, 30.0);
        assert!(result.is_err());
    }

    #[test]
    fn validate_duration_boundary_exact() {
        let metadata = AudioMetadata {
            duration_secs: 30.02,
            sample_rate: 44100,
            channels: 2,
            codec: "aac".into(),
            bit_rate: None,
        };
        // Exactly at tolerance boundary (0.02)
        let result = validate_duration(&metadata, 30.0);
        assert!(result.is_ok());
    }

    #[test]
    fn validate_duration_boundary_exceeded() {
        let metadata = AudioMetadata {
            duration_secs: 30.021,
            sample_rate: 44100,
            channels: 2,
            codec: "aac".into(),
            bit_rate: None,
        };
        // Just outside tolerance boundary
        let result = validate_duration(&metadata, 30.0);
        assert!(result.is_err());
    }

    // ---------------------------------------------------------------
    // validate_metadata tests
    // ---------------------------------------------------------------

    #[test]
    fn validate_metadata_valid() {
        let metadata = AudioMetadata {
            duration_secs: 30.0,
            sample_rate: 44100,
            channels: 2,
            codec: "aac".into(),
            bit_rate: None,
        };
        let result = validate_metadata(&metadata);
        assert!(result.is_ok());
    }

    #[test]
    fn validate_metadata_zero_sample_rate() {
        let metadata = AudioMetadata {
            duration_secs: 30.0,
            sample_rate: 0,
            channels: 2,
            codec: "aac".into(),
            bit_rate: None,
        };
        let result = validate_metadata(&metadata);
        assert!(result.is_err());
    }

    #[test]
    fn validate_metadata_zero_channels() {
        let metadata = AudioMetadata {
            duration_secs: 30.0,
            sample_rate: 44100,
            channels: 0,
            codec: "aac".into(),
            bit_rate: None,
        };
        let result = validate_metadata(&metadata);
        assert!(result.is_err());
    }

    #[test]
    fn validate_metadata_zero_duration() {
        let metadata = AudioMetadata {
            duration_secs: 0.0,
            sample_rate: 44100,
            channels: 2,
            codec: "aac".into(),
            bit_rate: None,
        };
        let result = validate_metadata(&metadata);
        assert!(result.is_err());
    }

    #[test]
    fn validate_metadata_negative_duration() {
        let metadata = AudioMetadata {
            duration_secs: -1.0,
            sample_rate: 44100,
            channels: 2,
            codec: "aac".into(),
            bit_rate: None,
        };
        let result = validate_metadata(&metadata);
        assert!(result.is_err());
    }

    // ---------------------------------------------------------------
    // Tolerance constant tests
    // ---------------------------------------------------------------

    #[test]
    fn duration_tolerance_is_half_frame_at_24fps() {
        // At 24fps, one frame = 1/24 ≈ 0.0417 seconds
        // Half frame ≈ 0.0208 seconds
        // Our tolerance is 0.02 seconds, which is slightly less than half frame
        assert!((DURATION_TOLERANCE - 0.02).abs() < f64::EPSILON);
    }
}
