//! Animation definitions tying keyframes to an animation type.
//!
//! An [`Animation`] groups a sequence of keyframes for a single
//! property, along with an [`AnimationType`] that determines how
//! the keyframes are interpolated.
//!
//! # Animation Types
//!
//! | Type | Description |
//! |---|---|
//! | `Static` | Constant value (first keyframe only) |
//! | `Linear` | Linear interpolation between keyframes |
//! | `EaseIn` | Cubic ease-in between keyframes |
//! | `EaseOut` | Cubic ease-out between keyframes |
//! | `EaseInOut` | Cubic ease-in-out between keyframes |
//! | `Bezier` | Bezier interpolation (structure only, future) |
//!
//! # Examples
//!
//! ```
//! use renderer_motion::animation::{Animation, AnimationType};
//! use renderer_motion::keyframe::{Keyframe, KeyframeProperty};
//!
//! let anim = Animation::new(
//!     AnimationType::Linear,
//!     vec![
//!         Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
//!         Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
//!     ],
//! );
//! assert_eq!(anim.animation_type(), AnimationType::Linear);
//! ```

use serde::{Deserialize, Serialize};

use crate::easing::{BezierControlPoints, EasingFunction};
use crate::keyframe::{Keyframe, PropertyType};

/// The type of interpolation used between keyframes.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum AnimationType {
    /// No interpolation — use first keyframe value for entire duration.
    Static,

    /// Linear interpolation between keyframes.
    Linear,

    /// Ease-in (slow start, fast end).
    EaseIn,

    /// Ease-out (fast start, slow end).
    EaseOut,

    /// Ease-in-out (slow start and end).
    EaseInOut,

    /// Bezier curve interpolation (control points in `Animation::bezier_points`).
    Bezier,

    /// Hold — value stays constant until the next keyframe, then snaps.
    Hold,
}

impl AnimationType {
    /// Returns the string name of this animation type.
    pub fn as_str(&self) -> &'static str {
        match self {
            Self::Static => "static",
            Self::Linear => "linear",
            Self::EaseIn => "ease_in",
            Self::EaseOut => "ease_out",
            Self::EaseInOut => "ease_in_out",
            Self::Bezier => "bezier",
            Self::Hold => "hold",
        }
    }

    /// Parses an animation type from a string (case-insensitive).
    pub fn from_name(name: &str) -> Option<Self> {
        match name.to_ascii_lowercase().replace('-', "_").as_str() {
            "static" => Some(Self::Static),
            "linear" => Some(Self::Linear),
            "ease_in" | "easein" => Some(Self::EaseIn),
            "ease_out" | "easeout" => Some(Self::EaseOut),
            "ease_in_out" | "easeinout" => Some(Self::EaseInOut),
            "bezier" => Some(Self::Bezier),
            "hold" => Some(Self::Hold),
            _ => None,
        }
    }

    /// Maps this animation type to the corresponding easing function.
    pub fn to_easing_function(self) -> EasingFunction {
        match self {
            Self::Static | Self::Linear => EasingFunction::Linear,
            Self::EaseIn => EasingFunction::EaseIn,
            Self::EaseOut => EasingFunction::EaseOut,
            Self::EaseInOut => EasingFunction::EaseInOut,
            Self::Bezier => EasingFunction::Bezier,
            Self::Hold => EasingFunction::Hold,
        }
    }
}

impl std::fmt::Display for AnimationType {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{}", self.as_str())
    }
}

/// An animation sequence for a single property.
///
/// Contains an ordered list of keyframes and the animation type
/// that controls interpolation between them.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Animation {
    /// The interpolation type for this animation.
    #[serde(rename = "type")]
    animation_type: AnimationType,

    /// Ordered keyframes (must be sorted by time).
    keyframes: Vec<Keyframe>,

    /// Optional Bezier control points for `AnimationType::Bezier`.
    /// Ignored for other animation types.
    #[serde(skip_serializing_if = "Option::is_none")]
    bezier_points: Option<BezierControlPoints>,
}

impl Animation {
    /// Creates a new animation with the given type and keyframes.
    ///
    /// Keyframes should be sorted by time. The engine does not
    /// re-sort them — callers must ensure correct order.
    pub fn new(animation_type: AnimationType, keyframes: Vec<Keyframe>) -> Self {
        Self {
            animation_type,
            keyframes,
            bezier_points: None,
        }
    }

    /// Creates a new Bezier animation with control points.
    ///
    /// This is a convenience constructor for Bezier animations that
    /// bundles the control points with the animation.
    pub fn new_bezier(keyframes: Vec<Keyframe>, p1: (f64, f64), p2: (f64, f64)) -> Self {
        Self {
            animation_type: AnimationType::Bezier,
            keyframes,
            bezier_points: Some(BezierControlPoints::new(p1.0, p1.1, p2.0, p2.1)),
        }
    }

    /// Sets the Bezier control points for this animation.
    pub fn with_bezier_points(mut self, points: BezierControlPoints) -> Self {
        self.bezier_points = Some(points);
        self
    }

    /// Returns the animation type.
    pub fn animation_type(&self) -> AnimationType {
        self.animation_type
    }

    /// Returns a reference to the keyframes.
    pub fn keyframes(&self) -> &[Keyframe] {
        &self.keyframes
    }

    /// Returns the Bezier control points, if set.
    pub fn bezier_points(&self) -> Option<&BezierControlPoints> {
        self.bezier_points.as_ref()
    }

    /// Returns the number of keyframes.
    pub fn keyframe_count(&self) -> usize {
        self.keyframes.len()
    }

    /// Returns the time of the first keyframe, or `None` if empty.
    pub fn start_time(&self) -> Option<f64> {
        self.keyframes.first().map(|kf| kf.time)
    }

    /// Returns the time of the last keyframe, or `None` if empty.
    pub fn end_time(&self) -> Option<f64> {
        self.keyframes.last().map(|kf| kf.time)
    }

    /// Returns the duration (end_time - start_time), or 0.0 if < 2 keyframes.
    pub fn duration(&self) -> f64 {
        match (self.start_time(), self.end_time()) {
            (Some(start), Some(end)) => (end - start).max(0.0),
            _ => 0.0,
        }
    }

    /// Returns the property type of the first keyframe, or `None` if empty.
    pub fn property_type(&self) -> Option<PropertyType> {
        self.keyframes.first().map(|kf| kf.property.property_type())
    }

    /// Returns true if this animation has no keyframes.
    pub fn is_empty(&self) -> bool {
        self.keyframes.is_empty()
    }

    /// Returns true if this is a static animation (single keyframe).
    pub fn is_static(&self) -> bool {
        self.animation_type == AnimationType::Static || self.keyframes.len() <= 1
    }

    /// Returns true if the animation spans the given time.
    pub fn covers_time(&self, time: f64) -> bool {
        match (self.start_time(), self.end_time()) {
            (Some(start), Some(end)) => time >= start && time <= end,
            _ => false,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::keyframe::{Keyframe, KeyframeProperty};

    // ------------------------------------------------------------------
    // AnimationType tests
    // ------------------------------------------------------------------

    #[test]
    fn animation_type_as_str_static() {
        assert_eq!(AnimationType::Static.as_str(), "static");
    }

    #[test]
    fn animation_type_as_str_linear() {
        assert_eq!(AnimationType::Linear.as_str(), "linear");
    }

    #[test]
    fn animation_type_as_str_ease_in() {
        assert_eq!(AnimationType::EaseIn.as_str(), "ease_in");
    }

    #[test]
    fn animation_type_as_str_ease_out() {
        assert_eq!(AnimationType::EaseOut.as_str(), "ease_out");
    }

    #[test]
    fn animation_type_as_str_ease_in_out() {
        assert_eq!(AnimationType::EaseInOut.as_str(), "ease_in_out");
    }

    #[test]
    fn animation_type_as_str_bezier() {
        assert_eq!(AnimationType::Bezier.as_str(), "bezier");
    }

    #[test]
    fn animation_type_from_name_linear() {
        assert_eq!(
            AnimationType::from_name("linear"),
            Some(AnimationType::Linear)
        );
    }

    #[test]
    fn animation_type_from_name_static() {
        assert_eq!(
            AnimationType::from_name("static"),
            Some(AnimationType::Static)
        );
    }

    #[test]
    fn animation_type_from_name_case_insensitive() {
        assert_eq!(
            AnimationType::from_name("EASE_IN_OUT"),
            Some(AnimationType::EaseInOut)
        );
    }

    #[test]
    fn animation_type_from_name_no_hyphens() {
        assert_eq!(
            AnimationType::from_name("easeinout"),
            Some(AnimationType::EaseInOut)
        );
    }

    #[test]
    fn animation_type_from_name_unknown() {
        assert_eq!(AnimationType::from_name("spring"), None);
    }

    #[test]
    fn animation_type_to_easing_function_linear() {
        assert_eq!(
            AnimationType::Linear.to_easing_function(),
            EasingFunction::Linear
        );
    }

    #[test]
    fn animation_type_to_easing_function_ease_in() {
        assert_eq!(
            AnimationType::EaseIn.to_easing_function(),
            EasingFunction::EaseIn
        );
    }

    #[test]
    fn animation_type_to_easing_function_ease_out() {
        assert_eq!(
            AnimationType::EaseOut.to_easing_function(),
            EasingFunction::EaseOut
        );
    }

    #[test]
    fn animation_type_to_easing_function_ease_in_out() {
        assert_eq!(
            AnimationType::EaseInOut.to_easing_function(),
            EasingFunction::EaseInOut
        );
    }

    #[test]
    fn animation_type_to_easing_function_bezier() {
        assert_eq!(
            AnimationType::Bezier.to_easing_function(),
            EasingFunction::Bezier
        );
    }

    #[test]
    fn animation_type_to_easing_function_static() {
        assert_eq!(
            AnimationType::Static.to_easing_function(),
            EasingFunction::Linear
        );
    }

    #[test]
    fn animation_type_display() {
        assert_eq!(format!("{}", AnimationType::Linear), "linear");
    }

    #[test]
    fn animation_type_serde_roundtrip() {
        let types = [
            AnimationType::Static,
            AnimationType::Linear,
            AnimationType::EaseIn,
            AnimationType::EaseOut,
            AnimationType::EaseInOut,
            AnimationType::Bezier,
        ];
        for at in &types {
            let json = serde_json::to_string(at).unwrap();
            let parsed: AnimationType = serde_json::from_str(&json).unwrap();
            assert_eq!(*at, parsed);
        }
    }

    // ------------------------------------------------------------------
    // Animation tests
    // ------------------------------------------------------------------

    #[test]
    fn animation_new() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        assert_eq!(anim.animation_type(), AnimationType::Linear);
        assert_eq!(anim.keyframe_count(), 2);
    }

    #[test]
    fn animation_keyframes() {
        let kfs = vec![
            Keyframe::new(0.0, KeyframeProperty::Rotation(0.0)),
            Keyframe::new(1.0, KeyframeProperty::Rotation(90.0)),
        ];
        let anim = Animation::new(AnimationType::Linear, kfs.clone());
        assert_eq!(anim.keyframes(), &kfs);
    }

    #[test]
    fn animation_start_time() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.5, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(2.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        assert!((anim.start_time().unwrap() - 0.5).abs() < f64::EPSILON);
    }

    #[test]
    fn animation_end_time() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.5, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(2.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        assert!((anim.end_time().unwrap() - 2.0).abs() < f64::EPSILON);
    }

    #[test]
    fn animation_duration() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(3.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        assert!((anim.duration() - 3.0).abs() < f64::EPSILON);
    }

    #[test]
    fn animation_duration_empty() {
        let anim: Animation = Animation::new(AnimationType::Linear, vec![]);
        assert!((anim.duration() - 0.0).abs() < f64::EPSILON);
    }

    #[test]
    fn animation_is_empty() {
        let anim: Animation = Animation::new(AnimationType::Linear, vec![]);
        assert!(anim.is_empty());
    }

    #[test]
    fn animation_is_not_empty() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![Keyframe::new(0.0, KeyframeProperty::Opacity(1.0))],
        );
        assert!(!anim.is_empty());
    }

    #[test]
    fn animation_is_static_single_keyframe() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![Keyframe::new(0.0, KeyframeProperty::Opacity(1.0))],
        );
        assert!(anim.is_static());
    }

    #[test]
    fn animation_is_static_type() {
        let anim = Animation::new(AnimationType::Static, vec![]);
        assert!(anim.is_static());
    }

    #[test]
    fn animation_is_not_static_with_two_keyframes() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        assert!(!anim.is_static());
    }

    #[test]
    fn animation_covers_time() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(2.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        assert!(anim.covers_time(0.0));
        assert!(anim.covers_time(1.0));
        assert!(anim.covers_time(2.0));
        assert!(!anim.covers_time(3.0));
        assert!(!anim.covers_time(-1.0));
    }

    #[test]
    fn animation_covers_time_empty() {
        let anim: Animation = Animation::new(AnimationType::Linear, vec![]);
        assert!(!anim.covers_time(0.0));
    }

    #[test]
    fn animation_property_type() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![Keyframe::new(
                0.0,
                KeyframeProperty::Scale {
                    scale_x: 1.0,
                    scale_y: 1.0,
                },
            )],
        );
        assert_eq!(anim.property_type(), Some(PropertyType::Scale));
    }

    #[test]
    fn animation_serde_roundtrip() {
        let anim = Animation::new(
            AnimationType::EaseInOut,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        );
        let json = serde_json::to_string(&anim).unwrap();
        let parsed: Animation = serde_json::from_str(&json).unwrap();
        assert_eq!(anim, parsed);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_animation_module() {
        let source = include_str!("animation.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "animation.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("animation.rs");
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
                "animation.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("animation.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "animation.rs must not contain println! in production code"
        );
    }

    // ==================================================================
    // Hold AnimationType tests
    // ==================================================================

    #[test]
    fn animation_type_as_str_hold() {
        assert_eq!(AnimationType::Hold.as_str(), "hold");
    }

    #[test]
    fn animation_type_from_name_hold() {
        assert_eq!(AnimationType::from_name("hold"), Some(AnimationType::Hold));
    }

    #[test]
    fn animation_type_from_name_hold_hyphenated() {
        assert_eq!(AnimationType::from_name("hold"), Some(AnimationType::Hold));
    }

    #[test]
    fn animation_type_to_easing_function_hold() {
        assert_eq!(
            AnimationType::Hold.to_easing_function(),
            EasingFunction::Hold
        );
    }

    #[test]
    fn animation_type_serde_roundtrip_hold() {
        let json = serde_json::to_string(&AnimationType::Hold).unwrap();
        let parsed: AnimationType = serde_json::from_str(&json).unwrap();
        assert_eq!(AnimationType::Hold, parsed);
    }

    // ==================================================================
    // Bezier points on Animation tests
    // ==================================================================

    #[test]
    fn animation_new_no_bezier_points() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![Keyframe::new(0.0, KeyframeProperty::Opacity(0.0))],
        );
        assert!(anim.bezier_points().is_none());
    }

    #[test]
    fn animation_new_bezier() {
        let anim = Animation::new_bezier(
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
            (0.42, 0.0),
            (0.58, 1.0),
        );
        assert_eq!(anim.animation_type(), AnimationType::Bezier);
        let cp = anim.bezier_points().unwrap();
        assert_eq!(cp.p1, (0.42, 0.0));
        assert_eq!(cp.p2, (0.58, 1.0));
    }

    #[test]
    fn animation_with_bezier_points_builder() {
        let anim = Animation::new(
            AnimationType::Bezier,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        )
        .with_bezier_points(BezierControlPoints::ease_in_out());
        let cp = anim.bezier_points().unwrap();
        assert_eq!(cp.p1, (0.42, 0.0));
        assert_eq!(cp.p2, (0.58, 1.0));
    }

    #[test]
    fn animation_bezier_points_ignored_for_non_bezier() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![Keyframe::new(0.0, KeyframeProperty::Opacity(0.0))],
        );
        // bezier_points is None for non-bezier animations by default
        assert!(anim.bezier_points().is_none());
    }

    #[test]
    fn animation_serde_roundtrip_with_bezier_points() {
        let anim = Animation::new_bezier(
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
            (0.25, 0.1),
            (0.25, 1.0),
        );
        let json = serde_json::to_string(&anim).unwrap();
        let parsed: Animation = serde_json::from_str(&json).unwrap();
        assert_eq!(anim, parsed);
        let cp = parsed.bezier_points().unwrap();
        assert_eq!(cp.p1, (0.25, 0.1));
        assert_eq!(cp.p2, (0.25, 1.0));
    }

    #[test]
    fn animation_serde_omits_none_bezier_points() {
        let anim = Animation::new(
            AnimationType::Linear,
            vec![Keyframe::new(0.0, KeyframeProperty::Opacity(0.0))],
        );
        let json = serde_json::to_string(&anim).unwrap();
        assert!(!json.contains("bezier_points"));
    }
}
