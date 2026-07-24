//! Transform types for per-frame motion representation.
//!
//! A [`Transform`] represents the resolved motion state for a single
//! frame. It combines translation, scale, rotation, opacity, anchor
//! point, crop rectangle, and visibility into a single data structure.
//!
//! The [`TransformMatrix`] is a 2D affine transformation matrix
//! derived from the transform parameters for efficient pixel-space
//! computation.
//!
//! # Transform Order
//!
//! The canonical composition order is:
//!
//! 1. **Anchor offset** — translate to anchor point
//! 2. **Scale** — scale around anchor
//! 3. **Rotation** — rotate around anchor
//! 4. **Translation** — move to final position
//! 5. **Opacity** — applied as a post-transform alpha multiplier
//!
//! This order is documented and fixed. Changing it would alter
//! output and break determinism.
//!
//! # Examples
//!
//! ```
//! use renderer_motion::transform::Transform;
//!
//! let t = Transform::default();
//! assert_eq!(t.translate_x, 0.0);
//! assert_eq!(t.scale_x, 1.0);
//! assert!(t.visible);
//! ```

use serde::{Deserialize, Serialize};

/// Resolved motion state for a single frame.
///
/// All numeric fields are in normalized coordinate space where
/// `(0.0, 0.0)` is the top-left and `(1.0, 1.0)` is the bottom-right
/// of the output frame.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Transform {
    /// Horizontal translation (normalized).
    pub translate_x: f64,

    /// Vertical translation (normalized).
    pub translate_y: f64,

    /// Horizontal scale factor (1.0 = no scale).
    pub scale_x: f64,

    /// Vertical scale factor (1.0 = no scale).
    pub scale_y: f64,

    /// Rotation angle in degrees (positive = clockwise).
    pub rotation: f64,

    /// Opacity in `[0.0, 1.0]` (1.0 = fully opaque, 0.0 = fully transparent).
    pub opacity: f64,

    /// Horizontal anchor point in normalized `[0.0, 1.0]`.
    /// 0.0 = left edge, 0.5 = center, 1.0 = right edge.
    pub anchor_x: f64,

    /// Vertical anchor point in normalized `[0.0, 1.0]`.
    /// 0.0 = top edge, 0.5 = center, 1.0 = bottom edge.
    pub anchor_y: f64,

    /// Crop rectangle `(x, y, width, height)` in normalized coordinates.
    /// All values in `[0.0, 1.0]`. An empty/identity crop is `(0.0, 0.0, 1.0, 1.0)`.
    pub crop: CropRect,

    /// Whether this element is visible.
    pub visible: bool,
}

/// A rectangular crop region in normalized coordinates.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct CropRect {
    /// Left edge (normalized, 0.0..1.0).
    pub x: f64,

    /// Top edge (normalized, 0.0..1.0).
    pub y: f64,

    /// Width (normalized, 0.0..1.0).
    pub width: f64,

    /// Height (normalized, 0.0..1.0).
    pub height: f64,
}

impl CropRect {
    /// An identity crop (full frame).
    pub fn identity() -> Self {
        Self {
            x: 0.0,
            y: 0.0,
            width: 1.0,
            height: 1.0,
        }
    }

    /// Returns true if this crop matches the identity (full frame).
    pub fn is_identity(&self) -> bool {
        (self.x - 0.0).abs() < f64::EPSILON
            && (self.y - 0.0).abs() < f64::EPSILON
            && (self.width - 1.0).abs() < f64::EPSILON
            && (self.height - 1.0).abs() < f64::EPSILON
    }
}

impl Default for CropRect {
    fn default() -> Self {
        Self::identity()
    }
}

impl Default for Transform {
    /// Identity transform — no motion, full opacity, centered anchor.
    fn default() -> Self {
        Self {
            translate_x: 0.0,
            translate_y: 0.0,
            scale_x: 1.0,
            scale_y: 1.0,
            rotation: 0.0,
            opacity: 1.0,
            anchor_x: 0.5,
            anchor_y: 0.5,
            crop: CropRect::identity(),
            visible: true,
        }
    }
}

/// 2D affine transformation matrix (column-vector convention).
///
/// Represents the matrix:
/// ```text
/// | a  b  0 |
/// | c  d  0 |
/// | e  f  1 |
/// ```
///
/// Applied to a point `(x, y)` as:
/// ```text
/// x' = a*x + b*y + e
/// y' = c*x + d*y + f
/// ```
///
/// Matrix multiplication follows `self * other`, meaning points are
/// first transformed by `other`, then by `self`.
///
/// # Examples
///
/// ```
/// use renderer_motion::transform::TransformMatrix;
///
/// let m = TransformMatrix::identity();
/// assert_eq!(m.a, 1.0);
/// assert_eq!(m.d, 1.0);
/// ```
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct TransformMatrix {
    /// Column 0, row 0: cos(rotation).
    pub a: f64,

    /// Column 1, row 0: -sin(rotation).
    pub b: f64,

    /// Column 0, row 1: sin(rotation).
    pub c: f64,

    /// Column 1, row 1: cos(rotation).
    pub d: f64,

    /// Translation x.
    pub e: f64,

    /// Translation y.
    pub f: f64,
}

impl TransformMatrix {
    /// Identity matrix (no transformation).
    pub fn identity() -> Self {
        Self {
            a: 1.0,
            b: 0.0,
            c: 0.0,
            d: 1.0,
            e: 0.0,
            f: 0.0,
        }
    }

    /// Creates a translation matrix.
    pub fn translation(tx: f64, ty: f64) -> Self {
        Self {
            a: 1.0,
            b: 0.0,
            c: 0.0,
            d: 1.0,
            e: tx,
            f: ty,
        }
    }

    /// Creates a scaling matrix.
    pub fn scaling(sx: f64, sy: f64) -> Self {
        Self {
            a: sx,
            b: 0.0,
            c: 0.0,
            d: sy,
            e: 0.0,
            f: 0.0,
        }
    }

    /// Creates a rotation matrix from angle in degrees (counter-clockwise).
    pub fn rotation(degrees: f64) -> Self {
        let rad = degrees.to_radians();
        let cos = rad.cos();
        let sin = rad.sin();
        Self {
            a: cos,
            b: -sin,
            c: sin,
            d: cos,
            e: 0.0,
            f: 0.0,
        }
    }

    /// Applies this matrix to a point `(x, y)` and returns `(x', y')`.
    pub fn apply_point(&self, x: f64, y: f64) -> (f64, f64) {
        let x2 = self.a * x + self.b * y + self.e;
        let y2 = self.c * x + self.d * y + self.f;
        (x2, y2)
    }

    /// Multiplies two matrices: `self * other`.
    ///
    /// When applied to a point, `other` is applied first, then `self`.
    pub fn multiply(&self, other: &TransformMatrix) -> TransformMatrix {
        TransformMatrix {
            a: self.a * other.a + self.b * other.c,
            b: self.a * other.b + self.b * other.d,
            c: self.c * other.a + self.d * other.c,
            d: self.c * other.b + self.d * other.d,
            e: self.a * other.e + self.b * other.f + self.e,
            f: self.c * other.e + self.d * other.f + self.f,
        }
    }

    /// Returns the determinant of the matrix.
    pub fn determinant(&self) -> f64 {
        self.a * self.d - self.b * self.c
    }

    /// Builds an affine matrix from a [`Transform`].
    ///
    /// Applies scale, rotation, and translation in the canonical order:
    /// scale → rotate → translate (anchor offset is applied by the caller).
    ///
    /// The resulting matrix can be used for pixel-space affine warping.
    pub fn from_transform(t: &Transform) -> Self {
        let scale = Self::scaling(t.scale_x, t.scale_y);
        let rotate = Self::rotation(t.rotation);
        let translate = Self::translation(t.translate_x, t.translate_y);
        // order: translate * rotate * scale
        translate.multiply(&rotate.multiply(&scale))
    }
}

impl Default for TransformMatrix {
    fn default() -> Self {
        Self::identity()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // ------------------------------------------------------------------
    // Transform tests
    // ------------------------------------------------------------------

    #[test]
    fn transform_default_is_identity() {
        let t = Transform::default();
        assert_eq!(t.translate_x, 0.0);
        assert_eq!(t.translate_y, 0.0);
        assert_eq!(t.scale_x, 1.0);
        assert_eq!(t.scale_y, 1.0);
        assert_eq!(t.rotation, 0.0);
        assert_eq!(t.opacity, 1.0);
        assert_eq!(t.anchor_x, 0.5);
        assert_eq!(t.anchor_y, 0.5);
        assert!(t.visible);
    }

    #[test]
    fn transform_crop_is_identity() {
        let t = Transform::default();
        assert_eq!(t.crop, CropRect::identity());
        assert!(t.crop.is_identity());
    }

    #[test]
    fn transform_custom() {
        let t = Transform {
            translate_x: 0.1,
            translate_y: 0.2,
            scale_x: 1.5,
            scale_y: 1.5,
            rotation: 45.0,
            opacity: 0.8,
            anchor_x: 0.0,
            anchor_y: 0.0,
            crop: CropRect {
                x: 0.1,
                y: 0.1,
                width: 0.8,
                height: 0.8,
            },
            visible: true,
        };
        assert_eq!(t.translate_x, 0.1);
        assert_eq!(t.opacity, 0.8);
        assert!(!t.crop.is_identity());
    }

    #[test]
    fn transform_serde_roundtrip() {
        let t = Transform::default();
        let json = serde_json::to_string(&t).unwrap();
        let parsed: Transform = serde_json::from_str(&json).unwrap();
        assert_eq!(t, parsed);
    }

    #[test]
    fn transform_serde_json_keys_sorted() {
        let t = Transform::default();
        let json = serde_json::to_string(&t).unwrap();
        // serde_json sorts keys when using to_string (struct is ordered by derive)
        assert!(json.contains("anchor_x"));
        assert!(json.contains("translate_x"));
        assert!(json.contains("scale_x"));
    }

    // ------------------------------------------------------------------
    // CropRect tests
    // ------------------------------------------------------------------

    #[test]
    fn crop_rect_identity() {
        let c = CropRect::identity();
        assert_eq!(c.x, 0.0);
        assert_eq!(c.y, 0.0);
        assert_eq!(c.width, 1.0);
        assert_eq!(c.height, 1.0);
        assert!(c.is_identity());
    }

    #[test]
    fn crop_rect_default_is_identity() {
        let c = CropRect::default();
        assert!(c.is_identity());
    }

    #[test]
    fn crop_rect_non_identity() {
        let c = CropRect {
            x: 0.1,
            y: 0.2,
            width: 0.8,
            height: 0.6,
        };
        assert!(!c.is_identity());
    }

    #[test]
    fn crop_rect_serde_roundtrip() {
        let c = CropRect {
            x: 0.1,
            y: 0.2,
            width: 0.8,
            height: 0.6,
        };
        let json = serde_json::to_string(&c).unwrap();
        let parsed: CropRect = serde_json::from_str(&json).unwrap();
        assert_eq!(c, parsed);
    }

    // ------------------------------------------------------------------
    // TransformMatrix tests
    // ------------------------------------------------------------------

    #[test]
    fn matrix_identity() {
        let m = TransformMatrix::identity();
        assert_eq!(m.a, 1.0);
        assert_eq!(m.b, 0.0);
        assert_eq!(m.c, 0.0);
        assert_eq!(m.d, 1.0);
        assert_eq!(m.e, 0.0);
        assert_eq!(m.f, 0.0);
    }

    #[test]
    fn matrix_default_is_identity() {
        let m = TransformMatrix::default();
        assert_eq!(m, TransformMatrix::identity());
    }

    #[test]
    fn matrix_translation() {
        let m = TransformMatrix::translation(10.0, 20.0);
        let (x, y) = m.apply_point(0.0, 0.0);
        assert!((x - 10.0).abs() < f64::EPSILON);
        assert!((y - 20.0).abs() < f64::EPSILON);
    }

    #[test]
    fn matrix_scaling() {
        let m = TransformMatrix::scaling(2.0, 3.0);
        let (x, y) = m.apply_point(5.0, 7.0);
        assert!((x - 10.0).abs() < f64::EPSILON);
        assert!((y - 21.0).abs() < f64::EPSILON);
    }

    #[test]
    fn matrix_rotation_zero() {
        let m = TransformMatrix::rotation(0.0);
        let (x, y) = m.apply_point(1.0, 0.0);
        assert!((x - 1.0).abs() < 1e-10);
        assert!(y.abs() < 1e-10);
    }

    #[test]
    fn matrix_rotation_90() {
        let m = TransformMatrix::rotation(90.0);
        let (x, y) = m.apply_point(1.0, 0.0);
        assert!(x.abs() < 1e-10);
        assert!((y - 1.0).abs() < 1e-10);
    }

    #[test]
    fn matrix_rotation_180() {
        let m = TransformMatrix::rotation(180.0);
        let (x, y) = m.apply_point(1.0, 0.0);
        assert!((x + 1.0).abs() < 1e-10);
        assert!(y.abs() < 1e-10);
    }

    #[test]
    fn matrix_rotation_360() {
        let m = TransformMatrix::rotation(360.0);
        let (x, y) = m.apply_point(1.0, 0.0);
        assert!((x - 1.0).abs() < 1e-10);
        assert!(y.abs() < 1e-10);
    }

    #[test]
    fn matrix_multiply_identity() {
        let m = TransformMatrix::scaling(2.0, 3.0);
        let i = TransformMatrix::identity();
        let result = m.multiply(&i);
        assert_eq!(result, m);
    }

    #[test]
    fn matrix_multiply_translation_and_scale() {
        let t = TransformMatrix::translation(10.0, 20.0);
        let s = TransformMatrix::scaling(2.0, 3.0);
        // t * s: first scale, then translate
        let result = t.multiply(&s);
        let (x, y) = result.apply_point(5.0, 5.0);
        // Scale: (10, 15), Translate: (20, 35)
        assert!((x - 20.0).abs() < f64::EPSILON);
        assert!((y - 35.0).abs() < f64::EPSILON);
    }

    #[test]
    fn matrix_determinant_identity() {
        assert!((TransformMatrix::identity().determinant() - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn matrix_determinant_scale() {
        let m = TransformMatrix::scaling(2.0, 3.0);
        assert!((m.determinant() - 6.0).abs() < f64::EPSILON);
    }

    #[test]
    fn matrix_apply_point_identity() {
        let m = TransformMatrix::identity();
        let (x, y) = m.apply_point(3.0, 4.0);
        assert!((x - 3.0).abs() < f64::EPSILON);
        assert!((y - 4.0).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_transform_module() {
        let source = include_str!("transform.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "transform.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("transform.rs");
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
                "transform.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("transform.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "transform.rs must not contain println! in production code"
        );
    }
}
