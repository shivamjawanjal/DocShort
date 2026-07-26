//! Shared validation utilities for the DocShort rendering engine.
//!
//! This module provides domain-independent validation primitives that
//! are reused across multiple renderer crates. These are low-level
//! building blocks — each crate still performs its own domain-specific
//! validation on top.
//!
//! # Design Principles
//!
//! - **Semantic first** — only validation that represents the same concept
//!   across crates is extracted here
//! - **No error types** — functions return `Result<(), String>` to avoid
//!   coupling renderer-core to any crate's error hierarchy
//! - **Pure functions** — no state, no side effects, fully deterministic
//! - **Minimal API** — each function does exactly one thing
//!
//! # Examples
//!
//! ```
//! use renderer_core::validation::{validate_finite, validate_opacity, validate_dimensions};
//!
//! assert!(validate_finite(42.0, "value").is_ok());
//! assert!(validate_finite(f64::NAN, "value").is_err());
//!
//! assert!(validate_opacity(0.5, "opacity").is_ok());
//! assert!(validate_opacity(1.5, "opacity").is_err());
//!
//! assert!(validate_dimensions(1920, 1080, "canvas").is_ok());
//! assert!(validate_dimensions(0, 1080, "canvas").is_err());
//! ```

// -------------------------------------------------------------------
// Numeric validation
// -------------------------------------------------------------------

/// Validates that a value is finite (not NaN or infinity).
///
/// Returns `Ok(())` if the value is finite, `Err` with a descriptive
/// message otherwise.
///
/// # Arguments
///
/// * `value` - The value to check
/// * `name` - A human-readable name for the value (used in error messages)
///
/// # Examples
///
/// ```
/// use renderer_core::validation::validate_finite;
///
/// assert!(validate_finite(42.0, "brightness").is_ok());
/// assert!(validate_finite(f64::NAN, "brightness").is_err());
/// assert!(validate_finite(f64::INFINITY, "brightness").is_err());
/// ```
pub fn validate_finite(value: f64, name: &str) -> Result<(), String> {
    if !value.is_finite() {
        if value.is_nan() {
            return Err(format!("{name} must not be NaN"));
        }
        return Err(format!("{name} must not be infinite"));
    }
    Ok(())
}

/// Validates that a value is non-negative (>= 0.0).
///
/// Returns `Ok(())` if the value is non-negative, `Err` with a
/// descriptive message otherwise.
///
/// # Arguments
///
/// * `value` - The value to check
/// * `name` - A human-readable name for the value
///
/// # Examples
///
/// ```
/// use renderer_core::validation::validate_non_negative;
///
/// assert!(validate_non_negative(0.0, "scale").is_ok());
/// assert!(validate_non_negative(1.5, "scale").is_ok());
/// assert!(validate_non_negative(-0.1, "scale").is_err());
/// ```
pub fn validate_non_negative(value: f64, name: &str) -> Result<(), String> {
    if value < 0.0 {
        return Err(format!("{name} must be >= 0.0, got {value}"));
    }
    Ok(())
}

/// Validates that a value is strictly positive (> 0.0).
///
/// Returns `Ok(())` if the value is positive, `Err` with a
/// descriptive message otherwise.
///
/// # Arguments
///
/// * `value` - The value to check
/// * `name` - A human-readable name for the value
///
/// # Examples
///
/// ```
/// use renderer_core::validation::validate_positive;
///
/// assert!(validate_positive(1.0, "radius").is_ok());
/// assert!(validate_positive(0.0, "radius").is_err());
/// assert!(validate_positive(-1.0, "radius").is_err());
/// ```
pub fn validate_positive(value: f64, name: &str) -> Result<(), String> {
    if value <= 0.0 {
        return Err(format!("{name} must be > 0.0, got {value}"));
    }
    Ok(())
}

// -------------------------------------------------------------------
// Range validation
// -------------------------------------------------------------------

/// Validates that a value is within an inclusive range [min, max].
///
/// Returns `Ok(())` if the value is in range, `Err` with a
/// descriptive message otherwise.
///
/// # Arguments
///
/// * `value` - The value to check
/// * `min` - The minimum allowed value (inclusive)
/// * `max` - The maximum allowed value (inclusive)
/// * `name` - A human-readable name for the value
///
/// # Examples
///
/// ```
/// use renderer_core::validation::validate_in_range;
///
/// assert!(validate_in_range(0.5, 0.0, 1.0, "opacity").is_ok());
/// assert!(validate_in_range(0.0, 0.0, 1.0, "opacity").is_ok());
/// assert!(validate_in_range(1.0, 0.0, 1.0, "opacity").is_ok());
/// assert!(validate_in_range(1.5, 0.0, 1.0, "opacity").is_err());
/// ```
pub fn validate_in_range(value: f64, min: f64, max: f64, name: &str) -> Result<(), String> {
    if !(min..=max).contains(&value) {
        return Err(format!("{name} must be in [{min}, {max}], got {value}"));
    }
    Ok(())
}

// -------------------------------------------------------------------
// Domain-specific validators (shared across multiple crates)
// -------------------------------------------------------------------

/// Validates an opacity value is in the range [0.0, 1.0].
///
/// This validation is used by:
/// - renderer-motion (keyframe opacity)
/// - renderer-effects (opacity effect)
/// - renderer-compositor (layer opacity)
///
/// # Arguments
///
/// * `opacity` - The opacity value to validate
/// * `context` - A human-readable context (e.g., "keyframe", "layer")
///
/// # Examples
///
/// ```
/// use renderer_core::validation::validate_opacity;
///
/// assert!(validate_opacity(0.0, "keyframe").is_ok());
/// assert!(validate_opacity(0.5, "keyframe").is_ok());
/// assert!(validate_opacity(1.0, "keyframe").is_ok());
/// assert!(validate_opacity(1.5, "keyframe").is_err());
/// assert!(validate_opacity(-0.1, "keyframe").is_err());
/// ```
pub fn validate_opacity(opacity: f64, context: &str) -> Result<(), String> {
    validate_finite(opacity, &format!("{context} opacity"))?;
    validate_in_range(opacity, 0.0, 1.0, &format!("{context} opacity"))
}

/// Validates that dimensions are non-zero.
///
/// This validation is used by:
/// - renderer-compositor (canvas and layer dimensions)
/// - renderer-effects (frame dimensions for effects)
///
/// # Arguments
///
/// * `width` - The width to validate
/// * `height` - The height to validate
/// * `context` - A human-readable context (e.g., "canvas", "layer")
///
/// # Examples
///
/// ```
/// use renderer_core::validation::validate_dimensions;
///
/// assert!(validate_dimensions(1920, 1080, "canvas").is_ok());
/// assert!(validate_dimensions(1, 1, "canvas").is_ok());
/// assert!(validate_dimensions(0, 1080, "canvas").is_err());
/// assert!(validate_dimensions(1920, 0, "canvas").is_err());
/// ```
pub fn validate_dimensions(width: u32, height: u32, context: &str) -> Result<(), String> {
    if width == 0 || height == 0 {
        return Err(format!(
            "{context} dimensions must be non-zero, got {width}x{height}"
        ));
    }
    Ok(())
}

/// Validates that a frame index is within the valid range [0, max_frames).
///
/// # Arguments
///
/// * `frame_index` - The frame index to validate
/// * `max_frames` - The maximum number of frames (exclusive upper bound)
///
/// # Examples
///
/// ```
/// use renderer_core::validation::validate_frame_index;
///
/// assert!(validate_frame_index(0, 100).is_ok());
/// assert!(validate_frame_index(99, 100).is_ok());
/// assert!(validate_frame_index(100, 100).is_err());
/// ```
pub fn validate_frame_index(frame_index: u64, max_frames: u64) -> Result<(), String> {
    if frame_index >= max_frames {
        return Err(format!(
            "frame index {frame_index} exceeds maximum {max_frames}"
        ));
    }
    Ok(())
}

/// Validates that a value is NaN.
///
/// Returns `Ok(())` if the value is NaN, `Err` otherwise.
///
/// # Arguments
///
/// * `value` - The value to check
/// * `name` - A human-readable name for the value
///
/// # Examples
///
/// ```
/// use renderer_core::validation::validate_not_nan;
///
/// assert!(validate_not_nan(42.0, "value").is_ok());
/// assert!(validate_not_nan(f64::NAN, "value").is_err());
/// ```
pub fn validate_not_nan(value: f64, name: &str) -> Result<(), String> {
    if value.is_nan() {
        return Err(format!("{name} must not be NaN"));
    }
    Ok(())
}

/// Validates that a value is not infinite.
///
/// Returns `Ok(())` if the value is finite, `Err` otherwise.
///
/// # Arguments
///
/// * `value` - The value to check
/// * `name` - A human-readable name for the value
///
/// # Examples
///
/// ```
/// use renderer_core::validation::validate_not_infinite;
///
/// assert!(validate_not_infinite(42.0, "value").is_ok());
/// assert!(validate_not_infinite(f64::INFINITY, "value").is_err());
/// assert!(validate_not_infinite(f64::NEG_INFINITY, "value").is_err());
/// ```
pub fn validate_not_infinite(value: f64, name: &str) -> Result<(), String> {
    if value.is_infinite() {
        return Err(format!("{name} must not be infinite"));
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    // -------------------------------------------------------------------
    // validate_finite tests
    // -------------------------------------------------------------------

    #[test]
    fn finite_valid() {
        assert!(validate_finite(0.0, "test").is_ok());
        assert!(validate_finite(42.0, "test").is_ok());
        assert!(validate_finite(-42.0, "test").is_ok());
        assert!(validate_finite(f64::MIN, "test").is_ok());
        assert!(validate_finite(f64::MAX, "test").is_ok());
    }

    #[test]
    fn nan_invalid() {
        let result = validate_finite(f64::NAN, "test");
        assert!(result.is_err());
        assert!(result.unwrap_err().contains("NaN"));
    }

    #[test]
    fn infinity_invalid() {
        let result = validate_finite(f64::INFINITY, "test");
        assert!(result.is_err());
        assert!(result.unwrap_err().contains("infinite"));
    }

    #[test]
    fn negative_infinity_invalid() {
        let result = validate_finite(f64::NEG_INFINITY, "test");
        assert!(result.is_err());
        assert!(result.unwrap_err().contains("infinite"));
    }

    // -------------------------------------------------------------------
    // validate_non_negative tests
    // -------------------------------------------------------------------

    #[test]
    fn non_negative_zero_valid() {
        assert!(validate_non_negative(0.0, "test").is_ok());
    }

    #[test]
    fn non_negative_positive_valid() {
        assert!(validate_non_negative(1.0, "test").is_ok());
        assert!(validate_non_negative(100.0, "test").is_ok());
    }

    #[test]
    fn non_negative_negative_invalid() {
        let result = validate_non_negative(-0.1, "test");
        assert!(result.is_err());
        assert!(result.unwrap_err().contains(">= 0.0"));
    }

    // -------------------------------------------------------------------
    // validate_positive tests
    // -------------------------------------------------------------------

    #[test]
    fn positive_valid() {
        assert!(validate_positive(0.1, "test").is_ok());
        assert!(validate_positive(1.0, "test").is_ok());
        assert!(validate_positive(100.0, "test").is_ok());
    }

    #[test]
    fn positive_zero_invalid() {
        let result = validate_positive(0.0, "test");
        assert!(result.is_err());
        assert!(result.unwrap_err().contains("> 0.0"));
    }

    #[test]
    fn positive_negative_invalid() {
        let result = validate_positive(-1.0, "test");
        assert!(result.is_err());
    }

    // -------------------------------------------------------------------
    // validate_in_range tests
    // -------------------------------------------------------------------

    #[test]
    fn in_range_within_bounds() {
        assert!(validate_in_range(0.5, 0.0, 1.0, "test").is_ok());
    }

    #[test]
    fn in_range_at_min() {
        assert!(validate_in_range(0.0, 0.0, 1.0, "test").is_ok());
    }

    #[test]
    fn in_range_at_max() {
        assert!(validate_in_range(1.0, 0.0, 1.0, "test").is_ok());
    }

    #[test]
    fn in_range_below_min() {
        let result = validate_in_range(-0.1, 0.0, 1.0, "test");
        assert!(result.is_err());
        assert!(result.unwrap_err().contains("[0, 1]"));
    }

    #[test]
    fn in_range_above_max() {
        let result = validate_in_range(1.5, 0.0, 1.0, "test");
        assert!(result.is_err());
    }

    // -------------------------------------------------------------------
    // validate_opacity tests
    // -------------------------------------------------------------------

    #[test]
    fn opacity_zero_valid() {
        assert!(validate_opacity(0.0, "keyframe").is_ok());
    }

    #[test]
    fn opacity_one_valid() {
        assert!(validate_opacity(1.0, "keyframe").is_ok());
    }

    #[test]
    fn opacity_half_valid() {
        assert!(validate_opacity(0.5, "keyframe").is_ok());
    }

    #[test]
    fn opacity_negative_invalid() {
        assert!(validate_opacity(-0.1, "keyframe").is_err());
    }

    #[test]
    fn opacity_above_one_invalid() {
        assert!(validate_opacity(1.5, "keyframe").is_err());
    }

    #[test]
    fn opacity_nan_invalid() {
        assert!(validate_opacity(f64::NAN, "keyframe").is_err());
    }

    #[test]
    fn opacity_infinity_invalid() {
        assert!(validate_opacity(f64::INFINITY, "keyframe").is_err());
    }

    // -------------------------------------------------------------------
    // validate_dimensions tests
    // -------------------------------------------------------------------

    #[test]
    fn dimensions_valid() {
        assert!(validate_dimensions(1920, 1080, "canvas").is_ok());
        assert!(validate_dimensions(1, 1, "canvas").is_ok());
    }

    #[test]
    fn dimensions_zero_width_invalid() {
        let result = validate_dimensions(0, 1080, "canvas");
        assert!(result.is_err());
        assert!(result.unwrap_err().contains("non-zero"));
    }

    #[test]
    fn dimensions_zero_height_invalid() {
        let result = validate_dimensions(1920, 0, "canvas");
        assert!(result.is_err());
    }

    #[test]
    fn dimensions_both_zero_invalid() {
        let result = validate_dimensions(0, 0, "canvas");
        assert!(result.is_err());
    }

    // -------------------------------------------------------------------
    // validate_frame_index tests
    // -------------------------------------------------------------------

    #[test]
    fn frame_index_valid() {
        assert!(validate_frame_index(0, 100).is_ok());
        assert!(validate_frame_index(50, 100).is_ok());
        assert!(validate_frame_index(99, 100).is_ok());
    }

    #[test]
    fn frame_index_at_max_invalid() {
        let result = validate_frame_index(100, 100);
        assert!(result.is_err());
        assert!(result.unwrap_err().contains("exceeds maximum"));
    }

    #[test]
    fn frame_index_beyond_max_invalid() {
        assert!(validate_frame_index(500, 100).is_err());
    }

    // -------------------------------------------------------------------
    // validate_not_nan tests
    // -------------------------------------------------------------------

    #[test]
    fn not_nan_valid() {
        assert!(validate_not_nan(0.0, "test").is_ok());
        assert!(validate_not_nan(42.0, "test").is_ok());
        assert!(validate_not_nan(-42.0, "test").is_ok());
    }

    #[test]
    fn not_nan_nan_invalid() {
        let result = validate_not_nan(f64::NAN, "test");
        assert!(result.is_err());
        assert!(result.unwrap_err().contains("NaN"));
    }

    // -------------------------------------------------------------------
    // validate_not_infinite tests
    // -------------------------------------------------------------------

    #[test]
    fn not_infinite_valid() {
        assert!(validate_not_infinite(0.0, "test").is_ok());
        assert!(validate_not_infinite(42.0, "test").is_ok());
        assert!(validate_not_infinite(-42.0, "test").is_ok());
    }

    #[test]
    fn not_infinite_positive_infinity_invalid() {
        let result = validate_not_infinite(f64::INFINITY, "test");
        assert!(result.is_err());
        assert!(result.unwrap_err().contains("infinite"));
    }

    #[test]
    fn not_infinite_negative_infinity_invalid() {
        let result = validate_not_infinite(f64::NEG_INFINITY, "test");
        assert!(result.is_err());
    }

    // -------------------------------------------------------------------
    // Architecture tests
    // -------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_validation_module() {
        let source = include_str!("validation.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "validation.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("validation.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "validation.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("validation.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "validation.rs must not contain println! in production code"
        );
    }
}
