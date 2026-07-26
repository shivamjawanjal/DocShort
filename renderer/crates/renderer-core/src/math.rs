//! Shared 2D affine matrix implementation.
//!
//! This module provides the [`impl_affine_matrix!`] macro that generates
//! a standard set of 2D affine transformation matrix methods for any struct
//! with fields `a`, `b`, `c`, `d`, `e`, `f` (all `f64`).
//!
//! # Why a Macro?
//!
//! Both [`renderer_motion::transform::TransformMatrix`] and
//! [`renderer_camera::models::CameraMatrix`] share identical matrix
//! math (identity, translation, scaling, rotation, apply_point,
//! multiply, determinant) but differ in their domain-specific
//! constructors (`from_transform` vs `from_state`). A type alias
//! cannot have inherent methods added from another crate, so a macro
//! provides the shared implementation while preserving each type's
//! own inherent methods.
//!
//! # Matrix Layout
//!
//! The matrix follows column-vector convention:
//!
//! ```text
//! | a  b  0 |
//! | c  d  0 |
//! | e  f  1 |
//! ```
//!
//! Applied to a point `(x, y)` as:
//!
//! ```text
//! x' = a*x + b*y + e
//! y' = c*x + d*y + f
//! ```
//!
//! Matrix multiplication follows `self * other`, meaning points are
//! first transformed by `other`, then by `self`.

/// Generates shared 2D affine matrix methods for the given type.
///
/// The target type must be a struct with public fields:
/// `a`, `b`, `c`, `d`, `e`, `f` (all `f64`).
///
/// # Generated Methods
///
/// - `identity()` — identity matrix (no transformation)
/// - `translation(tx, ty)` — translation matrix
/// - `scaling(sx, sy)` — scaling matrix
/// - `rotation(degrees)` — rotation matrix (degrees, counter-clockwise)
/// - `apply_point(x, y)` — apply matrix to a point
/// - `multiply(other)` — matrix multiplication (`self * other`)
/// - `determinant()` — determinant of the matrix
///
/// Also generates `Default` (returns identity).
///
/// # Examples
///
/// ```ignore
/// #[derive(Debug, Clone, Copy, PartialEq)]
/// pub struct MyMatrix {
///     pub a: f64, pub b: f64,
///     pub c: f64, pub d: f64,
///     pub e: f64, pub f: f64,
/// }
///
/// renderer_core::impl_affine_matrix!(MyMatrix);
///
/// let m = MyMatrix::rotation(45.0);
/// let det = m.determinant();
/// ```
#[macro_export]
macro_rules! impl_affine_matrix {
    ($type:ident) => {
        impl $type {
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
            pub fn multiply(&self, other: &$type) -> $type {
                $type {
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
        }

        impl Default for $type {
            fn default() -> Self {
                Self::identity()
            }
        }
    };
}

#[cfg(test)]
mod tests {
    /// Test matrix for verifying the macro works correctly.
    #[derive(Debug, Clone, Copy, PartialEq)]
    struct TestMatrix {
        a: f64,
        b: f64,
        c: f64,
        d: f64,
        e: f64,
        f: f64,
    }

    impl_affine_matrix!(TestMatrix);

    #[test]
    fn identity_values() {
        let m = TestMatrix::identity();
        assert_eq!(m.a, 1.0);
        assert_eq!(m.b, 0.0);
        assert_eq!(m.c, 0.0);
        assert_eq!(m.d, 1.0);
        assert_eq!(m.e, 0.0);
        assert_eq!(m.f, 0.0);
    }

    #[test]
    fn default_is_identity() {
        let m = TestMatrix::default();
        assert_eq!(m, TestMatrix::identity());
    }

    #[test]
    fn translation_values() {
        let m = TestMatrix::translation(10.0, 20.0);
        let (x, y) = m.apply_point(0.0, 0.0);
        assert!((x - 10.0).abs() < f64::EPSILON);
        assert!((y - 20.0).abs() < f64::EPSILON);
    }

    #[test]
    fn scaling_values() {
        let m = TestMatrix::scaling(2.0, 3.0);
        let (x, y) = m.apply_point(5.0, 7.0);
        assert!((x - 10.0).abs() < f64::EPSILON);
        assert!((y - 21.0).abs() < f64::EPSILON);
    }

    #[test]
    fn rotation_90() {
        let m = TestMatrix::rotation(90.0);
        let (x, y) = m.apply_point(1.0, 0.0);
        assert!(x.abs() < 1e-10);
        assert!((y - 1.0).abs() < 1e-10);
    }

    #[test]
    fn rotation_180() {
        let m = TestMatrix::rotation(180.0);
        let (x, y) = m.apply_point(1.0, 0.0);
        assert!((x + 1.0).abs() < 1e-10);
        assert!(y.abs() < 1e-10);
    }

    #[test]
    fn rotation_360() {
        let m = TestMatrix::rotation(360.0);
        let (x, y) = m.apply_point(1.0, 0.0);
        assert!((x - 1.0).abs() < 1e-10);
        assert!(y.abs() < 1e-10);
    }

    #[test]
    fn multiply_identity() {
        let m = TestMatrix::scaling(2.0, 3.0);
        let i = TestMatrix::identity();
        let result = m.multiply(&i);
        assert_eq!(result, m);
    }

    #[test]
    fn multiply_translation_and_scale() {
        let t = TestMatrix::translation(10.0, 20.0);
        let s = TestMatrix::scaling(2.0, 3.0);
        let result = t.multiply(&s);
        let (x, y) = result.apply_point(5.0, 5.0);
        // Scale: (10, 15), Translate: (20, 35)
        assert!((x - 20.0).abs() < f64::EPSILON);
        assert!((y - 35.0).abs() < f64::EPSILON);
    }

    #[test]
    fn determinant_identity() {
        assert!((TestMatrix::identity().determinant() - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn determinant_scale() {
        let m = TestMatrix::scaling(2.0, 3.0);
        assert!((m.determinant() - 6.0).abs() < f64::EPSILON);
    }

    #[test]
    fn apply_point_identity() {
        let m = TestMatrix::identity();
        let (x, y) = m.apply_point(3.0, 4.0);
        assert!((x - 3.0).abs() < f64::EPSILON);
        assert!((y - 4.0).abs() < f64::EPSILON);
    }

    #[test]
    fn clone_and_copy() {
        let m1 = TestMatrix::rotation(45.0);
        let m2 = m1; // Copy
        assert_eq!(m1, m2);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_math_module() {
        let source = include_str!("math.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "math.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("math.rs");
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
                "math.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("math.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "math.rs must not contain println! in production code"
        );
    }
}
