//! Easing functions for animation interpolation.
//!
//! All easing functions accept a parameter `t` in the range `[0.0, 1.0]`
//! and return a value typically in the same range. The functions are
//! deterministic — identical input always produces identical output.
//!
//! # Supported Functions
//!
//! | Name | Description |
//! |---|---|
//! | `linear` | No easing (identity) |
//! | `ease_in` | Slow start, fast end (cubic) |
//! | `ease_out` | Fast start, slow end (cubic) |
//! | `ease_in_out` | Slow start, slow end (cubic) |
//!
//! # Bezier
//!
//! Cubic Bezier curves are supported structurally. The actual curve
//! evaluation is deferred to future integration when a full Bezier
//! evaluator is needed.
//!
//! # Examples
//!
//! ```
//! use renderer_motion::easing::{EasingFunction, evaluate_easing};
//!
//! assert!((evaluate_easing(EasingFunction::Linear, 0.5) - 0.5).abs() < f64::EPSILON);
//! ```

use serde::{Deserialize, Serialize};

/// An easing function used to modify the interpolation parameter `t`.
///
/// The easing function is applied to `t ∈ [0.0, 1.0]` before using
/// it to interpolate between keyframe values.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum EasingFunction {
    /// Linear interpolation — no easing.
    Linear,

    /// Ease-in (slow start, fast end). Cubic `t^3`.
    EaseIn,

    /// Ease-out (fast start, slow end). Cubic `1 - (1-t)^3`.
    EaseOut,

    /// Ease-in-out (slow start and end).
    EaseInOut,

    /// Bezier curve (control points stored separately).
    Bezier,
}

impl EasingFunction {
    /// Returns the string name of this easing function.
    pub fn as_str(&self) -> &'static str {
        match self {
            Self::Linear => "linear",
            Self::EaseIn => "ease-in",
            Self::EaseOut => "ease-out",
            Self::EaseInOut => "ease-in-out",
            Self::Bezier => "bezier",
        }
    }

    /// Parses an easing function from a string (case-insensitive).
    pub fn from_name(name: &str) -> Option<Self> {
        let normalized = name.to_ascii_lowercase().replace(['-', '_'], "");
        match normalized.as_str() {
            "linear" => Some(Self::Linear),
            "easein" => Some(Self::EaseIn),
            "easeout" => Some(Self::EaseOut),
            "easeinout" => Some(Self::EaseInOut),
            "bezier" => Some(Self::Bezier),
            _ => None,
        }
    }
}

impl std::fmt::Display for EasingFunction {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{}", self.as_str())
    }
}

/// Applies the easing function to the interpolation parameter.
///
/// `t` should be in `[0.0, 1.0]`. Output is typically in `[0.0, 1.0]`
/// but Bezier may produce values outside that range (which is valid
/// for overshoot effects).
///
/// # Examples
///
/// ```
/// use renderer_motion::easing::{EasingFunction, evaluate_easing};
///
/// assert!((evaluate_easing(EasingFunction::Linear, 0.0)).abs() < f64::EPSILON);
/// assert!((evaluate_easing(EasingFunction::Linear, 1.0) - 1.0).abs() < f64::EPSILON);
/// ```
pub fn evaluate_easing(function: EasingFunction, t: f64) -> f64 {
    let clamped = t.clamp(0.0, 1.0);
    match function {
        EasingFunction::Linear => linear(clamped),
        EasingFunction::EaseIn => ease_in(clamped),
        EasingFunction::EaseOut => ease_out(clamped),
        EasingFunction::EaseInOut => ease_in_out(clamped),
        // Bezier evaluation without control points defaults to linear
        EasingFunction::Bezier => linear(clamped),
    }
}

/// Linear easing — no modification to `t`.
fn linear(t: f64) -> f64 {
    t
}

/// Ease-in: cubic `t^3`.
fn ease_in(t: f64) -> f64 {
    t * t * t
}

/// Ease-out: cubic `1 - (1-t)^3`.
fn ease_out(t: f64) -> f64 {
    let inv = 1.0 - t;
    1.0 - inv * inv * inv
}

/// Ease-in-out: combination of ease-in for first half, ease-out for second half.
fn ease_in_out(t: f64) -> f64 {
    if t < 0.5 {
        4.0 * t * t * t
    } else {
        let neg2t_plus2 = -2.0 * t + 2.0;
        1.0 - neg2t_plus2 * neg2t_plus2 * neg2t_plus2 / 2.0
    }
}

/// Cubic Bezier curve control points.
///
/// A cubic Bezier is defined by four control points:
/// P0 = (0, 0), P1 = (x1, y1), P2 = (x2, y2), P3 = (1, 1).
///
/// The `x` values must be in `[0.0, 1.0]` for a valid animation curve.
/// The `y` values can exceed `[0.0, 1.0]` for overshoot effects.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct BezierControlPoints {
    /// First control point (x1, y1).
    pub p1: (f64, f64),
    /// Second control point (x2, y2).
    pub p2: (f64, f64),
}

impl BezierControlPoints {
    /// Creates new Bezier control points.
    ///
    /// # Arguments
    ///
    /// * `x1` - x-coordinate of first control point (typically 0.0..1.0)
    /// * `y1` - y-coordinate of first control point
    /// * `x2` - x-coordinate of second control point (typically 0.0..1.0)
    /// * `y2` - y-coordinate of second control point
    pub fn new(x1: f64, y1: f64, x2: f64, y2: f64) -> Self {
        Self {
            p1: (x1, y1),
            p2: (x2, y2),
        }
    }

    /// Standard CSS `ease`: cubic-bezier(0.25, 0.1, 0.25, 1.0).
    pub fn ease() -> Self {
        Self::new(0.25, 0.1, 0.25, 1.0)
    }

    /// Standard CSS `ease-in`: cubic-bezier(0.42, 0.0, 1.0, 1.0).
    pub fn ease_in() -> Self {
        Self::new(0.42, 0.0, 1.0, 1.0)
    }

    /// Standard CSS `ease-out`: cubic-bezier(0.0, 0.0, 0.58, 1.0).
    pub fn ease_out() -> Self {
        Self::new(0.0, 0.0, 0.58, 1.0)
    }

    /// Standard CSS `ease-in-out`: cubic-bezier(0.42, 0.0, 0.58, 1.0).
    pub fn ease_in_out() -> Self {
        Self::new(0.42, 0.0, 0.58, 1.0)
    }

    /// Linear Bezier (identity): cubic-bezier(0.0, 0.0, 1.0, 1.0).
    pub fn linear() -> Self {
        Self::new(0.0, 0.0, 1.0, 1.0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // ------------------------------------------------------------------
    // EasingFunction enum tests
    // ------------------------------------------------------------------

    #[test]
    fn easing_function_as_str_linear() {
        assert_eq!(EasingFunction::Linear.as_str(), "linear");
    }

    #[test]
    fn easing_function_as_str_ease_in() {
        assert_eq!(EasingFunction::EaseIn.as_str(), "ease-in");
    }

    #[test]
    fn easing_function_as_str_ease_out() {
        assert_eq!(EasingFunction::EaseOut.as_str(), "ease-out");
    }

    #[test]
    fn easing_function_as_str_ease_in_out() {
        assert_eq!(EasingFunction::EaseInOut.as_str(), "ease-in-out");
    }

    #[test]
    fn easing_function_as_str_bezier() {
        assert_eq!(EasingFunction::Bezier.as_str(), "bezier");
    }

    #[test]
    fn easing_function_from_name_linear() {
        assert_eq!(
            EasingFunction::from_name("linear"),
            Some(EasingFunction::Linear)
        );
    }

    #[test]
    fn easing_function_from_name_ease_in() {
        assert_eq!(
            EasingFunction::from_name("ease-in"),
            Some(EasingFunction::EaseIn)
        );
    }

    #[test]
    fn easing_function_from_name_ease_out() {
        assert_eq!(
            EasingFunction::from_name("ease-out"),
            Some(EasingFunction::EaseOut)
        );
    }

    #[test]
    fn easing_function_from_name_ease_in_out() {
        assert_eq!(
            EasingFunction::from_name("ease-in-out"),
            Some(EasingFunction::EaseInOut)
        );
    }

    #[test]
    fn easing_function_from_name_case_insensitive() {
        assert_eq!(
            EasingFunction::from_name("EASE_IN"),
            Some(EasingFunction::EaseIn)
        );
    }

    #[test]
    fn easing_function_from_name_no_hyphens() {
        assert_eq!(
            EasingFunction::from_name("easeinout"),
            Some(EasingFunction::EaseInOut)
        );
    }

    #[test]
    fn easing_function_from_name_unknown() {
        assert_eq!(EasingFunction::from_name("elastic"), None);
    }

    #[test]
    fn easing_function_from_name_bezier() {
        assert_eq!(
            EasingFunction::from_name("bezier"),
            Some(EasingFunction::Bezier)
        );
    }

    #[test]
    fn easing_function_display() {
        assert_eq!(format!("{}", EasingFunction::Linear), "linear");
    }

    #[test]
    fn easing_function_serde_roundtrip() {
        let functions = [
            EasingFunction::Linear,
            EasingFunction::EaseIn,
            EasingFunction::EaseOut,
            EasingFunction::EaseInOut,
            EasingFunction::Bezier,
        ];
        for func in &functions {
            let json = serde_json::to_string(func).unwrap();
            let parsed: EasingFunction = serde_json::from_str(&json).unwrap();
            assert_eq!(*func, parsed);
        }
    }

    // ------------------------------------------------------------------
    // Linear easing tests
    // ------------------------------------------------------------------

    #[test]
    fn linear_at_zero() {
        assert!((evaluate_easing(EasingFunction::Linear, 0.0)).abs() < f64::EPSILON);
    }

    #[test]
    fn linear_at_one() {
        assert!((evaluate_easing(EasingFunction::Linear, 1.0) - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn linear_at_half() {
        assert!((evaluate_easing(EasingFunction::Linear, 0.5) - 0.5).abs() < f64::EPSILON);
    }

    #[test]
    fn linear_at_quarter() {
        assert!((evaluate_easing(EasingFunction::Linear, 0.25) - 0.25).abs() < f64::EPSILON);
    }

    #[test]
    fn linear_clamp_below() {
        assert!((evaluate_easing(EasingFunction::Linear, -0.5)).abs() < f64::EPSILON);
    }

    #[test]
    fn linear_clamp_above() {
        assert!((evaluate_easing(EasingFunction::Linear, 1.5) - 1.0).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // Ease-in tests
    // ------------------------------------------------------------------

    #[test]
    fn ease_in_at_zero() {
        assert!((evaluate_easing(EasingFunction::EaseIn, 0.0)).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_in_at_one() {
        assert!((evaluate_easing(EasingFunction::EaseIn, 1.0) - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_in_at_half() {
        let result = evaluate_easing(EasingFunction::EaseIn, 0.5);
        assert!((result - 0.125).abs() < 1e-10); // 0.5^3 = 0.125
    }

    #[test]
    fn ease_in_quarter() {
        let result = evaluate_easing(EasingFunction::EaseIn, 0.25);
        assert!((result - 0.015625).abs() < 1e-10); // 0.25^3 = 0.015625
    }

    #[test]
    fn ease_in_three_quarter() {
        let result = evaluate_easing(EasingFunction::EaseIn, 0.75);
        assert!((result - 0.421875).abs() < 1e-10); // 0.75^3 = 0.421875
    }

    #[test]
    fn ease_in_clamp_below() {
        assert!((evaluate_easing(EasingFunction::EaseIn, -0.5)).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_in_clamp_above() {
        assert!((evaluate_easing(EasingFunction::EaseIn, 1.5) - 1.0).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // Ease-out tests
    // ------------------------------------------------------------------

    #[test]
    fn ease_out_at_zero() {
        assert!((evaluate_easing(EasingFunction::EaseOut, 0.0)).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_out_at_one() {
        assert!((evaluate_easing(EasingFunction::EaseOut, 1.0) - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_out_at_half() {
        let result = evaluate_easing(EasingFunction::EaseOut, 0.5);
        assert!((result - 0.875).abs() < 1e-10); // 1 - (1-0.5)^3 = 0.875
    }

    #[test]
    fn ease_out_quarter() {
        let result = evaluate_easing(EasingFunction::EaseOut, 0.25);
        assert!((result - 0.578125).abs() < 1e-10); // 1 - 0.75^3 = 0.578125
    }

    #[test]
    fn ease_out_three_quarter() {
        let result = evaluate_easing(EasingFunction::EaseOut, 0.75);
        assert!((result - 0.984375).abs() < 1e-10); // 1 - 0.25^3 = 0.984375
    }

    #[test]
    fn ease_out_clamp_below() {
        assert!((evaluate_easing(EasingFunction::EaseOut, -0.5)).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_out_clamp_above() {
        assert!((evaluate_easing(EasingFunction::EaseOut, 1.5) - 1.0).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // Ease-in-out tests
    // ------------------------------------------------------------------

    #[test]
    fn ease_in_out_at_zero() {
        assert!((evaluate_easing(EasingFunction::EaseInOut, 0.0)).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_in_out_at_one() {
        assert!((evaluate_easing(EasingFunction::EaseInOut, 1.0) - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_in_out_at_half() {
        // At t=0.5: 4 * 0.5^3 = 0.5 (switches branch at exactly 0.5)
        let result = evaluate_easing(EasingFunction::EaseInOut, 0.5);
        assert!((result - 0.5).abs() < 1e-10);
    }

    #[test]
    fn ease_in_out_quarter() {
        // First branch: 4 * 0.25^3 = 0.0625
        let result = evaluate_easing(EasingFunction::EaseInOut, 0.25);
        assert!((result - 0.0625).abs() < 1e-10);
    }

    #[test]
    fn ease_in_out_three_quarter() {
        // Second branch: 1 - (-2*0.75 + 2)^3 / 2 = 1 - 0.5^3 / 2 = 0.9375
        let result = evaluate_easing(EasingFunction::EaseInOut, 0.75);
        assert!((result - 0.9375).abs() < 1e-10);
    }

    #[test]
    fn ease_in_out_clamp_below() {
        assert!((evaluate_easing(EasingFunction::EaseInOut, -0.5)).abs() < f64::EPSILON);
    }

    #[test]
    fn ease_in_out_clamp_above() {
        assert!((evaluate_easing(EasingFunction::EaseInOut, 1.5) - 1.0).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // Bezier defaults to linear
    // ------------------------------------------------------------------

    #[test]
    fn bezier_defaults_to_linear() {
        assert!((evaluate_easing(EasingFunction::Bezier, 0.5) - 0.5).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // Determinism tests
    // ------------------------------------------------------------------

    #[test]
    fn easing_deterministic() {
        for t in [0.0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0] {
            let r1 = evaluate_easing(EasingFunction::EaseIn, t);
            let r2 = evaluate_easing(EasingFunction::EaseIn, t);
            assert_eq!(r1, r2);
        }
    }

    #[test]
    fn easing_monotonic_linear() {
        let mut prev = evaluate_easing(EasingFunction::Linear, 0.0);
        for i in 1..=100 {
            let t = i as f64 / 100.0;
            let val = evaluate_easing(EasingFunction::Linear, t);
            assert!(val >= prev, "linear must be monotonically non-decreasing");
            prev = val;
        }
    }

    #[test]
    fn easing_monotonic_ease_in() {
        let mut prev = evaluate_easing(EasingFunction::EaseIn, 0.0);
        for i in 1..=100 {
            let t = i as f64 / 100.0;
            let val = evaluate_easing(EasingFunction::EaseIn, t);
            assert!(val >= prev, "ease-in must be monotonically non-decreasing");
            prev = val;
        }
    }

    #[test]
    fn easing_monotonic_ease_out() {
        let mut prev = evaluate_easing(EasingFunction::EaseOut, 0.0);
        for i in 1..=100 {
            let t = i as f64 / 100.0;
            let val = evaluate_easing(EasingFunction::EaseOut, t);
            assert!(val >= prev, "ease-out must be monotonically non-decreasing");
            prev = val;
        }
    }

    #[test]
    fn easing_monotonic_ease_in_out() {
        let mut prev = evaluate_easing(EasingFunction::EaseInOut, 0.0);
        for i in 1..=100 {
            let t = i as f64 / 100.0;
            let val = evaluate_easing(EasingFunction::EaseInOut, t);
            assert!(
                val >= prev,
                "ease-in-out must be monotonically non-decreasing"
            );
            prev = val;
        }
    }

    // ------------------------------------------------------------------
    // BezierControlPoints tests
    // ------------------------------------------------------------------

    #[test]
    fn bezier_control_points_new() {
        let cp = BezierControlPoints::new(0.1, 0.2, 0.3, 0.4);
        assert_eq!(cp.p1, (0.1, 0.2));
        assert_eq!(cp.p2, (0.3, 0.4));
    }

    #[test]
    fn bezier_control_points_ease() {
        let cp = BezierControlPoints::ease();
        assert_eq!(cp.p1, (0.25, 0.1));
        assert_eq!(cp.p2, (0.25, 1.0));
    }

    #[test]
    fn bezier_control_points_ease_in() {
        let cp = BezierControlPoints::ease_in();
        assert_eq!(cp.p1, (0.42, 0.0));
        assert_eq!(cp.p2, (1.0, 1.0));
    }

    #[test]
    fn bezier_control_points_ease_out() {
        let cp = BezierControlPoints::ease_out();
        assert_eq!(cp.p1, (0.0, 0.0));
        assert_eq!(cp.p2, (0.58, 1.0));
    }

    #[test]
    fn bezier_control_points_ease_in_out() {
        let cp = BezierControlPoints::ease_in_out();
        assert_eq!(cp.p1, (0.42, 0.0));
        assert_eq!(cp.p2, (0.58, 1.0));
    }

    #[test]
    fn bezier_control_points_linear() {
        let cp = BezierControlPoints::linear();
        assert_eq!(cp.p1, (0.0, 0.0));
        assert_eq!(cp.p2, (1.0, 1.0));
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_easing_module() {
        let source = include_str!("easing.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "easing.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("easing.rs");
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
                "easing.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("easing.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "easing.rs must not contain println! in production code"
        );
    }
}
