//! Keyframe definitions for animation interpolation.
//!
//! A [`Keyframe`] defines a value at a specific time point. Between
//! keyframes, values are interpolated using the configured easing
//! function.
//!
//! # Supported Properties
//!
//! - **Position** (`x`, `y`) — Translation in normalized coordinates.
//! - **Scale** (`scale_x`, `scale_y`) — Scale factors (1.0 = identity).
//! - **Rotation** — Angle in degrees.
//! - **Opacity** — Alpha value in `[0.0, 1.0]`.
//! - **Anchor Point** (`anchor_x`, `anchor_y`) — Normalized anchor.
//! - **Crop** (`crop_x`, `crop_y`, `crop_w`, `crop_h`) — Normalized crop rect.
//! - **Visibility** — Boolean on/off.
//!
//! # Examples
//!
//! ```
//! use renderer_motion::keyframe::{Keyframe, KeyframeProperty};
//!
//! let kf = Keyframe::new(0.0, KeyframeProperty::Opacity(1.0));
//! assert_eq!(kf.time, 0.0);
//! ```

use serde::{Deserialize, Serialize};

/// A single keyframe in an animation sequence.
///
/// Each keyframe has a time (in seconds) and a property value.
/// Animations consist of ordered keyframes; values between them
/// are interpolated.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Keyframe {
    /// Time of this keyframe in seconds (must be >= 0.0).
    pub time: f64,

    /// The property value at this keyframe.
    pub property: KeyframeProperty,
}

impl Keyframe {
    /// Creates a new keyframe at the given time.
    pub fn new(time: f64, property: KeyframeProperty) -> Self {
        Self { time, property }
    }
}

/// An animatable property value at a specific point in time.
///
/// Each variant holds the concrete value for one property type.
/// The interpolation logic determines how to blend between two
/// property values of the same variant.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub enum KeyframeProperty {
    /// Position `(x, y)` in normalized coordinates.
    Position { x: f64, y: f64 },

    /// Scale `(scale_x, scale_y)`. 1.0 = no scaling.
    Scale { scale_x: f64, scale_y: f64 },

    /// Rotation angle in degrees (positive = clockwise).
    Rotation(f64),

    /// Opacity in `[0.0, 1.0]`.
    Opacity(f64),

    /// Anchor point `(x, y)` in normalized coordinates.
    AnchorPoint { x: f64, y: f64 },

    /// Crop rectangle `(x, y, width, height)` in normalized coordinates.
    Crop {
        x: f64,
        y: f64,
        width: f64,
        height: f64,
    },

    /// Visibility toggle.
    Visible(bool),
}

/// A property type tag for keyframe classification.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PropertyType {
    /// Translation / position.
    Position,
    /// Scale factor.
    Scale,
    /// Rotation angle.
    Rotation,
    /// Opacity / alpha.
    Opacity,
    /// Anchor point.
    AnchorPoint,
    /// Crop rectangle.
    Crop,
    /// Visibility toggle.
    Visibility,
}

impl KeyframeProperty {
    /// Returns the property type tag for this property.
    pub fn property_type(&self) -> PropertyType {
        match self {
            Self::Position { .. } => PropertyType::Position,
            Self::Scale { .. } => PropertyType::Scale,
            Self::Rotation(_) => PropertyType::Rotation,
            Self::Opacity(_) => PropertyType::Opacity,
            Self::AnchorPoint { .. } => PropertyType::AnchorPoint,
            Self::Crop { .. } => PropertyType::Crop,
            Self::Visible(_) => PropertyType::Visibility,
        }
    }

    /// Extracts the scalar value if this is a scalar property (Opacity, Rotation).
    /// Returns `None` for multi-field or boolean properties.
    pub fn as_scalar(&self) -> Option<f64> {
        match self {
            Self::Opacity(v) => Some(*v),
            Self::Rotation(v) => Some(*v),
            _ => None,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // ------------------------------------------------------------------
    // Keyframe tests
    // ------------------------------------------------------------------

    #[test]
    fn keyframe_new() {
        let kf = Keyframe::new(0.5, KeyframeProperty::Opacity(0.8));
        assert!((kf.time - 0.5).abs() < f64::EPSILON);
    }

    #[test]
    fn keyframe_serde_roundtrip() {
        let kf = Keyframe::new(1.0, KeyframeProperty::Position { x: 0.5, y: 0.3 });
        let json = serde_json::to_string(&kf).unwrap();
        let parsed: Keyframe = serde_json::from_str(&json).unwrap();
        assert_eq!(kf, parsed);
    }

    #[test]
    fn keyframe_clone() {
        let kf = Keyframe::new(0.0, KeyframeProperty::Rotation(45.0));
        let cloned = kf.clone();
        assert_eq!(kf, cloned);
    }

    // ------------------------------------------------------------------
    // KeyframeProperty tests
    // ------------------------------------------------------------------

    #[test]
    fn property_position() {
        let p = KeyframeProperty::Position { x: 0.1, y: 0.2 };
        assert_eq!(p.property_type(), PropertyType::Position);
        assert!(p.as_scalar().is_none());
    }

    #[test]
    fn property_scale() {
        let p = KeyframeProperty::Scale {
            scale_x: 1.5,
            scale_y: 2.0,
        };
        assert_eq!(p.property_type(), PropertyType::Scale);
        assert!(p.as_scalar().is_none());
    }

    #[test]
    fn property_rotation() {
        let p = KeyframeProperty::Rotation(45.0);
        assert_eq!(p.property_type(), PropertyType::Rotation);
        assert!((p.as_scalar().unwrap() - 45.0).abs() < f64::EPSILON);
    }

    #[test]
    fn property_opacity() {
        let p = KeyframeProperty::Opacity(0.7);
        assert_eq!(p.property_type(), PropertyType::Opacity);
        assert!((p.as_scalar().unwrap() - 0.7).abs() < f64::EPSILON);
    }

    #[test]
    fn property_anchor_point() {
        let p = KeyframeProperty::AnchorPoint { x: 0.5, y: 0.5 };
        assert_eq!(p.property_type(), PropertyType::AnchorPoint);
        assert!(p.as_scalar().is_none());
    }

    #[test]
    fn property_crop() {
        let p = KeyframeProperty::Crop {
            x: 0.1,
            y: 0.2,
            width: 0.8,
            height: 0.6,
        };
        assert_eq!(p.property_type(), PropertyType::Crop);
        assert!(p.as_scalar().is_none());
    }

    #[test]
    fn property_visible() {
        let p = KeyframeProperty::Visible(true);
        assert_eq!(p.property_type(), PropertyType::Visibility);
        assert!(p.as_scalar().is_none());
    }

    #[test]
    fn property_serde_roundtrip_all_variants() {
        let properties = vec![
            KeyframeProperty::Position { x: 0.1, y: 0.2 },
            KeyframeProperty::Scale {
                scale_x: 1.5,
                scale_y: 2.0,
            },
            KeyframeProperty::Rotation(45.0),
            KeyframeProperty::Opacity(0.7),
            KeyframeProperty::AnchorPoint { x: 0.5, y: 0.5 },
            KeyframeProperty::Crop {
                x: 0.1,
                y: 0.2,
                width: 0.8,
                height: 0.6,
            },
            KeyframeProperty::Visible(true),
            KeyframeProperty::Visible(false),
        ];
        for prop in &properties {
            let json = serde_json::to_string(prop).unwrap();
            let parsed: KeyframeProperty = serde_json::from_str(&json).unwrap();
            assert_eq!(*prop, parsed);
        }
    }

    // ------------------------------------------------------------------
    // PropertyType tests
    // ------------------------------------------------------------------

    #[test]
    fn property_type_serde_roundtrip() {
        let types = [
            PropertyType::Position,
            PropertyType::Scale,
            PropertyType::Rotation,
            PropertyType::Opacity,
            PropertyType::AnchorPoint,
            PropertyType::Crop,
            PropertyType::Visibility,
        ];
        for pt in &types {
            let json = serde_json::to_string(pt).unwrap();
            let parsed: PropertyType = serde_json::from_str(&json).unwrap();
            assert_eq!(*pt, parsed);
        }
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_keyframe_module() {
        let source = include_str!("keyframe.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "keyframe.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("keyframe.rs");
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
                "keyframe.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("keyframe.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "keyframe.rs must not contain println! in production code"
        );
    }
}
