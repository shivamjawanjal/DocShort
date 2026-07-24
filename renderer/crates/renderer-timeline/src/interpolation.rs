//! Interpolation modes for timeline animations and transitions.
//!
//! Each variant represents a standard easing curve applied to a
//! parameter `t ∈ [0.0, 1.0]`. The [`InterpolationMode::apply`]
//! method maps an input `t` to an output value using the selected
//! curve.
//!
//! Future interpolation types can be added by extending this enum.
//! The [`InterpolationMode::from_str`] parser accepts both
//! hyphenated and lowercase forms for AITL compatibility.

use std::fmt;

use serde::{Deserialize, Serialize};

/// Supported interpolation (easing) modes for camera motion and
/// transitions.
///
/// # Determinism
///
/// All modes are pure functions of `t`. Given the same `t`, the
/// output is always identical. No randomness or external state.
///
/// # Examples
///
/// ```rust
/// use renderer_timeline::interpolation::InterpolationMode;
///
/// let mode = InterpolationMode::EaseInOut;
/// let result = mode.apply(0.5);
/// assert!((result - 0.5).abs() < f64::EPSILON);
/// ```
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum InterpolationMode {
    /// Linear interpolation: `f(t) = t`.
    Linear,

    /// Hold interpolation: `f(t) = 0` for `t < 1.0`, `f(t) = 1` for `t ≥ 1.0`.
    /// Useful for discrete state changes.
    Hold,

    /// Ease-in: slow start, accelerating. `f(t) = t²`.
    EaseIn,

    /// Ease-out: fast start, decelerating. `f(t) = 1 - (1 - t)²`.
    EaseOut,

    /// Ease-in-out: slow start and end. `f(t) = 2t²` for `t < 0.5`,
    /// `f(t) = 1 - (-2t + 2)² / 2` for `t ≥ 0.5`.
    EaseInOut,
}

impl InterpolationMode {
    /// Apply the interpolation curve to a parameter `t`.
    ///
    /// `t` is clamped to `[0.0, 1.0]` before evaluation.
    ///
    /// # Arguments
    ///
    /// * `t` - Normalized time parameter, typically `0.0` at start
    ///   and `1.0` at end of an animation segment.
    ///
    /// # Returns
    ///
    /// The interpolated value, also in `[0.0, 1.0]` for all standard
    /// modes.
    #[must_use]
    pub fn apply(self, t: f64) -> f64 {
        let t = t.clamp(0.0, 1.0);
        match self {
            Self::Linear => t,
            Self::Hold => {
                if t >= 1.0 {
                    1.0
                } else {
                    0.0
                }
            }
            Self::EaseIn => t * t,
            Self::EaseOut => 1.0 - (1.0 - t) * (1.0 - t),
            Self::EaseInOut => {
                if t < 0.5 {
                    2.0 * t * t
                } else {
                    1.0 - (-2.0 * t + 2.0).powi(2) / 2.0
                }
            }
        }
    }

    /// Interpolate between two `f64` values using this mode.
    ///
    /// Equivalent to `start + (end - start) * self.apply(t)`.
    #[must_use]
    pub fn interpolate_f64(self, start: f64, end: f64, t: f64) -> f64 {
        start + (end - start) * self.apply(t)
    }

    /// Interpolate between two `[f64; 2]` position vectors.
    #[must_use]
    pub fn interpolate_position(self, start: [f64; 2], end: [f64; 2], t: f64) -> [f64; 2] {
        [
            self.interpolate_f64(start[0], end[0], t),
            self.interpolate_f64(start[1], end[1], t),
        ]
    }

    /// Get a static string name for this mode.
    #[must_use]
    pub fn as_str(self) -> &'static str {
        match self {
            Self::Linear => "linear",
            Self::Hold => "hold",
            Self::EaseIn => "ease-in",
            Self::EaseOut => "ease-out",
            Self::EaseInOut => "ease-in-out",
        }
    }
}

impl fmt::Display for InterpolationMode {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.as_str())
    }
}

impl std::str::FromStr for InterpolationMode {
    type Err = String;

    /// Parse an interpolation mode from a string.
    ///
    /// Accepts both hyphenated forms (`"ease-in-out"`) and
    /// non-hyphenated forms (`"easeinout"`, `"EaseIn"`).
    ///
    /// # Errors
    ///
    /// Returns an error string listing valid mode names if the
    /// input does not match any known mode.
    fn from_str(s: &str) -> Result<Self, Self::Err> {
        let normalized: String = s.chars().filter(|c| !c.is_whitespace()).collect();
        let lower = normalized.to_lowercase();
        let no_hyphens: String = lower.chars().filter(|c| *c != '-' && *c != '_').collect();

        match no_hyphens.as_str() {
            "linear" => Ok(Self::Linear),
            "hold" => Ok(Self::Hold),
            "easein" => Ok(Self::EaseIn),
            "easeout" => Ok(Self::EaseOut),
            "easeinout" => Ok(Self::EaseInOut),
            _ => Err(format!(
                "Unknown interpolation mode: '{s}'. Valid modes: linear, hold, ease-in, ease-out, ease-in-out"
            )),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // ------------------------------------------------------------------
    // Linear tests
    // ------------------------------------------------------------------

    #[test]
    fn linear_at_zero() {
        assert!((InterpolationMode::Linear.apply(0.0) - 0.0).abs() < f64::EPSILON);
    }

    #[test]
    fn linear_at_one() {
        assert!((InterpolationMode::Linear.apply(1.0) - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn linear_at_half() {
        assert!((InterpolationMode::Linear.apply(0.5) - 0.5).abs() < f64::EPSILON);
    }

    #[test]
    fn linear_at_quarter() {
        assert!((InterpolationMode::Linear.apply(0.25) - 0.25).abs() < f64::EPSILON);
    }

    #[test]
    fn linear_clamp_below() {
        assert!((InterpolationMode::Linear.apply(-0.5) - 0.0).abs() < f64::EPSILON);
    }

    #[test]
    fn linear_clamp_above() {
        assert!((InterpolationMode::Linear.apply(1.5) - 1.0).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // Hold tests
    // ------------------------------------------------------------------

    #[test]
    fn hold_at_zero() {
        assert!((InterpolationMode::Hold.apply(0.0) - 0.0).abs() < f64::EPSILON);
    }

    #[test]
    fn hold_at_half() {
        assert!((InterpolationMode::Hold.apply(0.5) - 0.0).abs() < f64::EPSILON);
    }

    #[test]
    fn hold_at_one() {
        assert!((InterpolationMode::Hold.apply(1.0) - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn hold_at_just_below_one() {
        assert!((InterpolationMode::Hold.apply(0.999) - 0.0).abs() < f64::EPSILON);
    }

    #[test]
    fn hold_clamp_above() {
        assert!((InterpolationMode::Hold.apply(1.5) - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn hold_clamp_below() {
        assert!((InterpolationMode::Hold.apply(-0.5) - 0.0).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // EaseIn tests
    // ------------------------------------------------------------------

    #[test]
    fn ease_in_at_zero() {
        assert!((InterpolationMode::EaseIn.apply(0.0) - 0.0).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_in_at_one() {
        assert!((InterpolationMode::EaseIn.apply(1.0) - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_in_at_half() {
        let result = InterpolationMode::EaseIn.apply(0.5);
        assert!((result - 0.25).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_in_quarter() {
        let result = InterpolationMode::EaseIn.apply(0.25);
        assert!((result - 0.0625).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_in_three_quarter() {
        let result = InterpolationMode::EaseIn.apply(0.75);
        assert!((result - 0.5625).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // EaseOut tests
    // ------------------------------------------------------------------

    #[test]
    fn ease_out_at_zero() {
        assert!((InterpolationMode::EaseOut.apply(0.0) - 0.0).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_out_at_one() {
        assert!((InterpolationMode::EaseOut.apply(1.0) - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_out_at_half() {
        let result = InterpolationMode::EaseOut.apply(0.5);
        assert!((result - 0.75).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_out_quarter() {
        let result = InterpolationMode::EaseOut.apply(0.25);
        assert!((result - 0.4375).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_out_three_quarter() {
        let result = InterpolationMode::EaseOut.apply(0.75);
        assert!((result - 0.9375).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // EaseInOut tests
    // ------------------------------------------------------------------

    #[test]
    fn ease_in_out_at_zero() {
        assert!((InterpolationMode::EaseInOut.apply(0.0) - 0.0).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_in_out_at_one() {
        assert!((InterpolationMode::EaseInOut.apply(1.0) - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_in_out_at_half() {
        let result = InterpolationMode::EaseInOut.apply(0.5);
        assert!((result - 0.5).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_in_out_quarter() {
        let result = InterpolationMode::EaseInOut.apply(0.25);
        // 2 * 0.25^2 = 2 * 0.0625 = 0.125
        assert!((result - 0.125).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_in_out_three_quarter() {
        let result = InterpolationMode::EaseInOut.apply(0.75);
        // 1 - (-2*0.75 + 2)^2 / 2 = 1 - (0.5)^2 / 2 = 1 - 0.125 = 0.875
        assert!((result - 0.875).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // Clamping tests
    // ------------------------------------------------------------------

    #[test]
    fn ease_in_clamp_below() {
        assert!((InterpolationMode::EaseIn.apply(-0.5) - 0.0).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_in_clamp_above() {
        assert!((InterpolationMode::EaseIn.apply(2.0) - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_out_clamp_below() {
        assert!((InterpolationMode::EaseOut.apply(-1.0) - 0.0).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_out_clamp_above() {
        assert!((InterpolationMode::EaseOut.apply(3.0) - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_in_out_clamp_below() {
        assert!((InterpolationMode::EaseInOut.apply(-0.1) - 0.0).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_in_out_clamp_above() {
        assert!((InterpolationMode::EaseInOut.apply(1.1) - 1.0).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // interpolate_f64 tests
    // ------------------------------------------------------------------

    #[test]
    fn interpolate_f64_linear() {
        let result = InterpolationMode::Linear.interpolate_f64(10.0, 20.0, 0.5);
        assert!((result - 15.0).abs() < f64::EPSILON);
    }

    #[test]
    fn interpolate_f64_ease_in() {
        let result = InterpolationMode::EaseIn.interpolate_f64(0.0, 100.0, 0.5);
        assert!((result - 25.0).abs() < f64::EPSILON);
    }

    #[test]
    fn interpolate_f64_ease_out() {
        let result = InterpolationMode::EaseOut.interpolate_f64(0.0, 100.0, 0.5);
        assert!((result - 75.0).abs() < f64::EPSILON);
    }

    #[test]
    fn interpolate_f64_at_zero() {
        let result = InterpolationMode::EaseIn.interpolate_f64(10.0, 20.0, 0.0);
        assert!((result - 10.0).abs() < f64::EPSILON);
    }

    #[test]
    fn interpolate_f64_at_one() {
        let result = InterpolationMode::EaseIn.interpolate_f64(10.0, 20.0, 1.0);
        assert!((result - 20.0).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // interpolate_position tests
    // ------------------------------------------------------------------

    #[test]
    fn interpolate_position_linear() {
        let result = InterpolationMode::Linear.interpolate_position([0.0, 0.0], [10.0, 20.0], 0.5);
        assert!((result[0] - 5.0).abs() < f64::EPSILON);
        assert!((result[1] - 10.0).abs() < f64::EPSILON);
    }

    #[test]
    fn interpolate_position_ease_in() {
        let result =
            InterpolationMode::EaseIn.interpolate_position([0.0, 0.0], [100.0, 100.0], 0.5);
        assert!((result[0] - 25.0).abs() < f64::EPSILON);
        assert!((result[1] - 25.0).abs() < f64::EPSILON);
    }

    #[test]
    fn interpolate_position_at_zero() {
        let result =
            InterpolationMode::EaseInOut.interpolate_position([5.0, 10.0], [50.0, 100.0], 0.0);
        assert!((result[0] - 5.0).abs() < f64::EPSILON);
        assert!((result[1] - 10.0).abs() < f64::EPSILON);
    }

    #[test]
    fn interpolate_position_at_one() {
        let result =
            InterpolationMode::EaseInOut.interpolate_position([5.0, 10.0], [50.0, 100.0], 1.0);
        assert!((result[0] - 50.0).abs() < f64::EPSILON);
        assert!((result[1] - 100.0).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // as_str tests
    // ------------------------------------------------------------------

    #[test]
    fn as_str_linear() {
        assert_eq!(InterpolationMode::Linear.as_str(), "linear");
    }

    #[test]
    fn as_str_hold() {
        assert_eq!(InterpolationMode::Hold.as_str(), "hold");
    }

    #[test]
    fn as_str_ease_in() {
        assert_eq!(InterpolationMode::EaseIn.as_str(), "ease-in");
    }

    #[test]
    fn as_str_ease_out() {
        assert_eq!(InterpolationMode::EaseOut.as_str(), "ease-out");
    }

    #[test]
    fn as_str_ease_in_out() {
        assert_eq!(InterpolationMode::EaseInOut.as_str(), "ease-in-out");
    }

    // ------------------------------------------------------------------
    // Display tests
    // ------------------------------------------------------------------

    #[test]
    fn display_all_modes() {
        assert_eq!(InterpolationMode::Linear.to_string(), "linear");
        assert_eq!(InterpolationMode::Hold.to_string(), "hold");
        assert_eq!(InterpolationMode::EaseIn.to_string(), "ease-in");
        assert_eq!(InterpolationMode::EaseOut.to_string(), "ease-out");
        assert_eq!(InterpolationMode::EaseInOut.to_string(), "ease-in-out");
    }

    // ------------------------------------------------------------------
    // FromStr tests
    // ------------------------------------------------------------------

    #[test]
    fn from_str_linear() {
        assert_eq!(
            "linear".parse::<InterpolationMode>(),
            Ok(InterpolationMode::Linear)
        );
    }

    #[test]
    fn from_str_hold() {
        assert_eq!(
            "hold".parse::<InterpolationMode>(),
            Ok(InterpolationMode::Hold)
        );
    }

    #[test]
    fn from_str_ease_in() {
        assert_eq!(
            "ease-in".parse::<InterpolationMode>(),
            Ok(InterpolationMode::EaseIn)
        );
    }

    #[test]
    fn from_str_ease_out() {
        assert_eq!(
            "ease-out".parse::<InterpolationMode>(),
            Ok(InterpolationMode::EaseOut)
        );
    }

    #[test]
    fn from_str_ease_in_out() {
        assert_eq!(
            "ease-in-out".parse::<InterpolationMode>(),
            Ok(InterpolationMode::EaseInOut)
        );
    }

    #[test]
    fn from_str_no_hyphens() {
        assert_eq!(
            "easeinout".parse::<InterpolationMode>(),
            Ok(InterpolationMode::EaseInOut)
        );
    }

    #[test]
    fn from_str_case_insensitive() {
        assert_eq!(
            "EaseIn".parse::<InterpolationMode>(),
            Ok(InterpolationMode::EaseIn)
        );
    }

    #[test]
    fn from_str_mixed_case() {
        assert_eq!(
            "EASE_OUT".parse::<InterpolationMode>(),
            Ok(InterpolationMode::EaseOut)
        );
    }

    #[test]
    fn from_str_with_whitespace() {
        assert_eq!(
            "  ease-in  ".parse::<InterpolationMode>(),
            Ok(InterpolationMode::EaseIn)
        );
    }

    #[test]
    fn from_str_invalid() {
        let result = "bounce".parse::<InterpolationMode>();
        assert!(result.is_err());
        let err = result.expect_err("should be error");
        assert!(err.contains("Unknown interpolation mode"));
        assert!(err.contains("bounce"));
    }

    // ------------------------------------------------------------------
    // Serialization tests
    // ------------------------------------------------------------------

    #[test]
    fn serialize_all_modes() {
        let modes = [
            InterpolationMode::Linear,
            InterpolationMode::Hold,
            InterpolationMode::EaseIn,
            InterpolationMode::EaseOut,
            InterpolationMode::EaseInOut,
        ];
        for mode in modes {
            let json = serde_json::to_string(&mode).expect("serialize");
            assert!(!json.is_empty());
            let parsed: InterpolationMode = serde_json::from_str(&json).expect("deserialize");
            assert_eq!(mode, parsed);
        }
    }

    #[test]
    fn deserialize_from_json_string() {
        let json = "\"ease-in-out\"";
        let mode: InterpolationMode = serde_json::from_str(json).expect("deserialize");
        assert_eq!(mode, InterpolationMode::EaseInOut);
    }

    // ------------------------------------------------------------------
    // Determinism tests
    // ------------------------------------------------------------------

    #[test]
    fn deterministic_same_input_same_output() {
        for mode in [
            InterpolationMode::Linear,
            InterpolationMode::Hold,
            InterpolationMode::EaseIn,
            InterpolationMode::EaseOut,
            InterpolationMode::EaseInOut,
        ] {
            for t in [0.0, 0.1, 0.25, 0.333, 0.5, 0.75, 0.9, 1.0] {
                let r1 = mode.apply(t);
                let r2 = mode.apply(t);
                assert!(
                    (r1 - r2).abs() < f64::EPSILON,
                    "Non-deterministic: mode={mode:?}, t={t}, r1={r1}, r2={r2}"
                );
            }
        }
    }

    #[test]
    fn deterministic_monotonic_linear() {
        let mut prev = 0.0;
        for i in 1..=100 {
            let t = f64::from(i) / 100.0;
            let val = InterpolationMode::Linear.apply(t);
            assert!(val >= prev, "Linear must be monotonic at t={t}");
            prev = val;
        }
    }

    #[test]
    fn deterministic_monotonic_ease_in() {
        let mut prev = 0.0;
        for i in 1..=100 {
            let t = f64::from(i) / 100.0;
            let val = InterpolationMode::EaseIn.apply(t);
            assert!(val >= prev, "EaseIn must be monotonic at t={t}");
            prev = val;
        }
    }

    #[test]
    fn deterministic_monotonic_ease_out() {
        let mut prev = 0.0;
        for i in 1..=100 {
            let t = f64::from(i) / 100.0;
            let val = InterpolationMode::EaseOut.apply(t);
            assert!(val >= prev, "EaseOut must be monotonic at t={t}");
            prev = val;
        }
    }

    #[test]
    fn deterministic_monotonic_ease_in_out() {
        let mut prev = 0.0;
        for i in 1..=100 {
            let t = f64::from(i) / 100.0;
            let val = InterpolationMode::EaseInOut.apply(t);
            assert!(val >= prev, "EaseInOut must be monotonic at t={t}");
            prev = val;
        }
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_interpolation_module() {
        let source = include_str!("interpolation.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "interpolation.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_interpolation_production() {
        let source = include_str!("interpolation.rs");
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
                "interpolation.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_todo_or_fixme() {
        let source = include_str!("interpolation.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let upper = line.to_uppercase();
            assert!(
                !upper.contains("TODO"),
                "interpolation.rs line {}: TODO found",
                i + 1
            );
            assert!(
                !upper.contains("FIXME"),
                "interpolation.rs line {}: FIXME found",
                i + 1
            );
            assert!(
                !upper.contains("HACK"),
                "interpolation.rs line {}: HACK found",
                i + 1
            );
        }
    }
}
