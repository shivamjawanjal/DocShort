//! Camera data models.
//!
//! Defines the core types used throughout the camera engine:
//! [`CameraPath`], [`CameraKeyframe`], [`CameraState`], and
//! [`CameraMovementType`].
//!
//! # Coordinate System
//!
//! All coordinates are in normalized space where:
//! - `(0.0, 0.0)` is the top-left corner
//! - `(1.0, 1.0)` is the bottom-right corner
//! - `zoom = 1.0` means no zoom (identity)
//! - `rotation` is in degrees (positive = clockwise)
//!
//! # Examples
//!
//! ```
//! use renderer_camera::models::{CameraPath, CameraKeyframe, CameraMovementType};
//!
//! let path = CameraPath::new(
//!     CameraMovementType::Pan,
//!     vec![
//!         CameraKeyframe::new(0.0, [0.0, 0.0], 1.0, 0.0),
//!         CameraKeyframe::new(2.0, [0.3, 0.0], 1.0, 0.0),
//!     ],
//! );
//! assert_eq!(path.movement_type(), CameraMovementType::Pan);
//! assert_eq!(path.keyframe_count(), 2);
//! ```

use serde::{Deserialize, Serialize};

use crate::errors::CameraError;

/// A single keyframe in a camera motion path.
///
/// Each keyframe defines the camera state at a specific point in time.
/// Between keyframes, values are linearly interpolated (or eased).
#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq)]
pub struct CameraKeyframe {
    /// Time of this keyframe in seconds (must be >= 0.0).
    pub time: f64,

    /// Camera position `[x, y]` in normalized coordinates.
    pub position: [f64; 2],

    /// Zoom factor (1.0 = no zoom, >1.0 = zoom in, <1.0 = zoom out).
    pub zoom: f64,

    /// Rotation angle in degrees (positive = clockwise).
    pub rotation: f64,
}

impl CameraKeyframe {
    /// Creates a new camera keyframe.
    pub fn new(time: f64, position: [f64; 2], zoom: f64, rotation: f64) -> Self {
        Self {
            time,
            position,
            zoom,
            rotation,
        }
    }
}

/// The type of camera movement.
///
/// Each movement type corresponds to a specific pattern of camera
/// animation. The engine evaluates these patterns differently to
/// produce the appropriate camera motion.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum CameraMovementType {
    /// No camera movement.
    Static,

    /// Horizontal and/or vertical pan.
    Pan,

    /// Zoom in or out.
    Zoom,

    /// Forward/backward dolly movement.
    Dolly,

    /// Circular orbit around a target point.
    Orbit,

    /// Track (follow) a moving subject.
    Tracking,

    /// Custom keyframe-based motion.
    Custom,
}

impl CameraMovementType {
    /// Returns the string representation of the movement type.
    pub fn as_str(&self) -> &'static str {
        match self {
            Self::Static => "static",
            Self::Pan => "pan",
            Self::Zoom => "zoom",
            Self::Dolly => "dolly",
            Self::Orbit => "orbit",
            Self::Tracking => "tracking",
            Self::Custom => "custom",
        }
    }
}

impl std::fmt::Display for CameraMovementType {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{}", self.as_str())
    }
}

/// A complete camera motion path.
///
/// A `CameraPath` consists of a movement type and an ordered sequence
/// of keyframes. The engine evaluates the path at any time point to
/// produce a [`CameraState`].
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct CameraPath {
    /// The type of camera movement.
    movement_type: CameraMovementType,

    /// Ordered keyframes (must be sorted by time, ascending).
    keyframes: Vec<CameraKeyframe>,
}

impl CameraPath {
    /// Creates a new camera path.
    ///
    /// # Arguments
    ///
    /// * `movement_type` — The type of camera movement.
    /// * `keyframes` — Ordered keyframes (must be sorted by time).
    pub fn new(movement_type: CameraMovementType, keyframes: Vec<CameraKeyframe>) -> Self {
        Self {
            movement_type,
            keyframes,
        }
    }

    /// Creates a static camera path (no movement).
    pub fn static_path() -> Self {
        Self {
            movement_type: CameraMovementType::Static,
            keyframes: vec![CameraKeyframe::new(0.0, [0.5, 0.5], 1.0, 0.0)],
        }
    }

    /// Returns the movement type.
    pub fn movement_type(&self) -> CameraMovementType {
        self.movement_type
    }

    /// Returns the keyframes.
    pub fn keyframes(&self) -> &[CameraKeyframe] {
        &self.keyframes
    }

    /// Returns the number of keyframes.
    pub fn keyframe_count(&self) -> usize {
        self.keyframes.len()
    }

    /// Returns the total duration of the path (time of last keyframe).
    ///
    /// Returns 0.0 if there are no keyframes.
    pub fn duration(&self) -> f64 {
        self.keyframes.last().map_or(0.0, |kf| kf.time)
    }

    /// Returns true if the path is empty (no keyframes).
    pub fn is_empty(&self) -> bool {
        self.keyframes.is_empty()
    }

    /// Returns the start time of the path.
    ///
    /// Returns 0.0 if there are no keyframes.
    pub fn start_time(&self) -> f64 {
        self.keyframes.first().map_or(0.0, |kf| kf.time)
    }
}

/// The resolved state of the camera at a specific point in time.
///
/// This is the output of camera evaluation. It represents the
/// complete camera configuration that should be applied for a frame.
#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq)]
pub struct CameraState {
    /// Camera position `[x, y]` in normalized coordinates.
    pub position: [f64; 2],

    /// Zoom factor (1.0 = identity).
    pub zoom: f64,

    /// Rotation angle in degrees.
    pub rotation: f64,
}

impl Default for CameraState {
    /// Default camera state — centered, no zoom, no rotation.
    fn default() -> Self {
        Self {
            position: [0.5, 0.5],
            zoom: 1.0,
            rotation: 0.0,
        }
    }
}

impl CameraState {
    /// Creates a new camera state.
    pub fn new(position: [f64; 2], zoom: f64, rotation: f64) -> Self {
        Self {
            position,
            zoom,
            rotation,
        }
    }

    /// Returns true if this state is the identity (no camera motion).
    pub fn is_identity(&self) -> bool {
        (self.position[0] - 0.5).abs() < f64::EPSILON
            && (self.position[1] - 0.5).abs() < f64::EPSILON
            && (self.zoom - 1.0).abs() < f64::EPSILON
            && self.rotation.abs() < f64::EPSILON
    }

    /// Converts this camera state to a 3x3 affine transformation matrix.
    ///
    /// The matrix applies camera transformations in the order:
    /// translate → rotate → scale (zoom).
    pub fn to_matrix(&self) -> CameraMatrix {
        CameraMatrix::from_state(self)
    }
}

/// A 3x3 affine transformation matrix for 2D camera operations.
///
/// Matrix layout (column-major):
/// ```text
/// | a  b  0 |
/// | c  d  0 |
/// | e  f  1 |
/// ```
///
/// Applied to point `(x, y)` as:
/// ```text
/// x' = a*x + b*y + e
/// y' = c*x + d*y + f
/// ```
///
/// The shared matrix methods (identity, translation, scaling, rotation,
/// apply_point, multiply, determinant, Default) are provided by the
/// [`renderer_core::impl_affine_matrix!`] macro.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct CameraMatrix {
    /// Column 0, row 0.
    pub a: f64,
    /// Column 1, row 0.
    pub b: f64,
    /// Column 0, row 1.
    pub c: f64,
    /// Column 1, row 1.
    pub d: f64,
    /// Translation x.
    pub e: f64,
    /// Translation y.
    pub f: f64,
}

// Shared matrix methods provided by renderer-core.
renderer_core::impl_affine_matrix!(CameraMatrix);

impl CameraMatrix {
    /// Builds an affine matrix from a [`CameraState`].
    ///
    /// Applies zoom, rotation, and translation in the order:
    /// scale → rotate → translate.
    pub fn from_state(state: &CameraState) -> Self {
        let scale = Self::scaling(state.zoom, state.zoom);
        let rotate = Self::rotation(state.rotation);
        let translate = Self::translation(state.position[0], state.position[1]);
        translate.multiply(&rotate.multiply(&scale))
    }
}

/// The output transform for a camera at a specific point in time.
///
/// Contains all properties needed to apply camera effects to a
/// rendered frame: position, zoom, rotation, opacity, and visibility.
#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq)]
pub struct CameraTransform {
    /// Camera position `[x, y]` in normalized coordinates.
    pub position: [f64; 2],

    /// Zoom factor (1.0 = identity).
    pub zoom: f64,

    /// Rotation angle in degrees.
    pub rotation: f64,

    /// Opacity multiplier (0.0 = fully transparent, 1.0 = fully opaque).
    pub opacity: f64,

    /// Whether the camera is visible.
    pub visible: bool,
}

/// Validates that a position value is finite (not NaN or Infinity).
pub fn validate_position_value(value: f64, name: &str) -> Result<(), CameraError> {
    if !value.is_finite() {
        if value.is_nan() {
            return Err(CameraError::NaNValue {
                message: format!("{name} must be finite, got NaN"),
            });
        }
        return Err(CameraError::InfinityValue {
            message: format!("{name} must be finite, got {value}"),
        });
    }
    Ok(())
}

/// Validates a zoom value.
pub fn validate_zoom_value(zoom: f64) -> Result<(), CameraError> {
    validate_position_value(zoom, "zoom")?;
    if !(0.1..=10.0).contains(&zoom) {
        return Err(CameraError::InvalidZoom {
            message: format!("zoom must be in [0.1, 10.0], got {zoom}"),
        });
    }
    Ok(())
}

/// Validates a rotation value.
pub fn validate_rotation_value(rotation: f64) -> Result<(), CameraError> {
    validate_position_value(rotation, "rotation")?;
    if rotation.abs() > 360.0 {
        return Err(CameraError::InvalidRotation {
            message: format!("rotation must be in [-360.0, 360.0], got {rotation}"),
        });
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    // ------------------------------------------------------------------
    // CameraKeyframe tests
    // ------------------------------------------------------------------

    #[test]
    fn keyframe_new() {
        let kf = CameraKeyframe::new(0.5, [0.1, 0.2], 1.5, 45.0);
        assert!((kf.time - 0.5).abs() < f64::EPSILON);
        assert!((kf.position[0] - 0.1).abs() < f64::EPSILON);
        assert!((kf.position[1] - 0.2).abs() < f64::EPSILON);
        assert!((kf.zoom - 1.5).abs() < f64::EPSILON);
        assert!((kf.rotation - 45.0).abs() < f64::EPSILON);
    }

    #[test]
    fn keyframe_serde_roundtrip() {
        let kf = CameraKeyframe::new(1.0, [0.3, 0.7], 1.2, 30.0);
        let json = serde_json::to_string(&kf).unwrap();
        let parsed: CameraKeyframe = serde_json::from_str(&json).unwrap();
        assert_eq!(kf, parsed);
    }

    #[test]
    fn keyframe_clone() {
        let kf = CameraKeyframe::new(0.0, [0.5, 0.5], 1.0, 0.0);
        let cloned = kf;
        assert_eq!(kf, cloned);
    }

    // ------------------------------------------------------------------
    // CameraMovementType tests
    // ------------------------------------------------------------------

    #[test]
    fn movement_type_as_str() {
        assert_eq!(CameraMovementType::Static.as_str(), "static");
        assert_eq!(CameraMovementType::Pan.as_str(), "pan");
        assert_eq!(CameraMovementType::Zoom.as_str(), "zoom");
        assert_eq!(CameraMovementType::Dolly.as_str(), "dolly");
        assert_eq!(CameraMovementType::Orbit.as_str(), "orbit");
        assert_eq!(CameraMovementType::Tracking.as_str(), "tracking");
        assert_eq!(CameraMovementType::Custom.as_str(), "custom");
    }

    #[test]
    fn movement_type_display() {
        let mt = CameraMovementType::Pan;
        assert_eq!(mt.to_string(), "pan");
    }

    #[test]
    fn movement_type_serde_roundtrip() {
        let types = [
            CameraMovementType::Static,
            CameraMovementType::Pan,
            CameraMovementType::Zoom,
            CameraMovementType::Dolly,
            CameraMovementType::Orbit,
            CameraMovementType::Tracking,
            CameraMovementType::Custom,
        ];
        for mt in &types {
            let json = serde_json::to_string(mt).unwrap();
            let parsed: CameraMovementType = serde_json::from_str(&json).unwrap();
            assert_eq!(*mt, parsed);
        }
    }

    // ------------------------------------------------------------------
    // CameraPath tests
    // ------------------------------------------------------------------

    #[test]
    fn path_new() {
        let path = CameraPath::new(
            CameraMovementType::Pan,
            vec![
                CameraKeyframe::new(0.0, [0.0, 0.0], 1.0, 0.0),
                CameraKeyframe::new(2.0, [1.0, 1.0], 1.0, 0.0),
            ],
        );
        assert_eq!(path.movement_type(), CameraMovementType::Pan);
        assert_eq!(path.keyframe_count(), 2);
    }

    #[test]
    fn path_static() {
        let path = CameraPath::static_path();
        assert_eq!(path.movement_type(), CameraMovementType::Static);
        assert_eq!(path.keyframe_count(), 1);
        assert!(!path.is_empty());
    }

    #[test]
    fn path_duration() {
        let path = CameraPath::new(
            CameraMovementType::Pan,
            vec![
                CameraKeyframe::new(0.5, [0.0, 0.0], 1.0, 0.0),
                CameraKeyframe::new(3.0, [1.0, 1.0], 1.0, 0.0),
            ],
        );
        assert!((path.duration() - 3.0).abs() < f64::EPSILON);
    }

    #[test]
    fn path_duration_empty() {
        let path = CameraPath::new(CameraMovementType::Static, vec![]);
        assert!((path.duration()).abs() < f64::EPSILON);
    }

    #[test]
    fn path_start_time() {
        let path = CameraPath::new(
            CameraMovementType::Pan,
            vec![
                CameraKeyframe::new(1.0, [0.0, 0.0], 1.0, 0.0),
                CameraKeyframe::new(3.0, [1.0, 1.0], 1.0, 0.0),
            ],
        );
        assert!((path.start_time() - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn path_serde_roundtrip() {
        let path = CameraPath::new(
            CameraMovementType::Zoom,
            vec![
                CameraKeyframe::new(0.0, [0.0, 0.0], 1.0, 0.0),
                CameraKeyframe::new(2.0, [0.5, 0.5], 2.0, 45.0),
            ],
        );
        let json = serde_json::to_string(&path).unwrap();
        let parsed: CameraPath = serde_json::from_str(&json).unwrap();
        assert_eq!(path, parsed);
    }

    // ------------------------------------------------------------------
    // CameraState tests
    // ------------------------------------------------------------------

    #[test]
    fn state_default() {
        let state = CameraState::default();
        assert!((state.position[0] - 0.5).abs() < f64::EPSILON);
        assert!((state.position[1] - 0.5).abs() < f64::EPSILON);
        assert!((state.zoom - 1.0).abs() < f64::EPSILON);
        assert!((state.rotation).abs() < f64::EPSILON);
    }

    #[test]
    fn state_is_identity_default() {
        let state = CameraState::default();
        assert!(state.is_identity());
    }

    #[test]
    fn state_is_identity_custom() {
        let state = CameraState::new([0.5, 0.5], 1.0, 0.0);
        assert!(state.is_identity());
    }

    #[test]
    fn state_not_identity() {
        let state = CameraState::new([0.0, 0.0], 1.0, 0.0);
        assert!(!state.is_identity());
    }

    #[test]
    fn state_serde_roundtrip() {
        let state = CameraState::new([0.3, 0.7], 1.5, 45.0);
        let json = serde_json::to_string(&state).unwrap();
        let parsed: CameraState = serde_json::from_str(&json).unwrap();
        assert_eq!(state, parsed);
    }

    // ------------------------------------------------------------------
    // CameraMatrix tests
    // ------------------------------------------------------------------

    #[test]
    fn matrix_identity() {
        let m = CameraMatrix::identity();
        assert_eq!(m.a, 1.0);
        assert_eq!(m.b, 0.0);
        assert_eq!(m.c, 0.0);
        assert_eq!(m.d, 1.0);
        assert_eq!(m.e, 0.0);
        assert_eq!(m.f, 0.0);
    }

    #[test]
    fn matrix_default_is_identity() {
        let m = CameraMatrix::default();
        assert_eq!(m, CameraMatrix::identity());
    }

    #[test]
    fn matrix_translation() {
        let m = CameraMatrix::translation(10.0, 20.0);
        let (x, y) = m.apply_point(0.0, 0.0);
        assert!((x - 10.0).abs() < f64::EPSILON);
        assert!((y - 20.0).abs() < f64::EPSILON);
    }

    #[test]
    fn matrix_scaling() {
        let m = CameraMatrix::scaling(2.0, 3.0);
        let (x, y) = m.apply_point(5.0, 7.0);
        assert!((x - 10.0).abs() < f64::EPSILON);
        assert!((y - 21.0).abs() < f64::EPSILON);
    }

    #[test]
    fn matrix_rotation_zero() {
        let m = CameraMatrix::rotation(0.0);
        let (x, y) = m.apply_point(1.0, 0.0);
        assert!((x - 1.0).abs() < 1e-10);
        assert!(y.abs() < 1e-10);
    }

    #[test]
    fn matrix_rotation_90() {
        let m = CameraMatrix::rotation(90.0);
        let (x, y) = m.apply_point(1.0, 0.0);
        assert!(x.abs() < 1e-10);
        assert!((y - 1.0).abs() < 1e-10);
    }

    #[test]
    fn matrix_rotation_180() {
        let m = CameraMatrix::rotation(180.0);
        let (x, y) = m.apply_point(1.0, 0.0);
        assert!((x + 1.0).abs() < 1e-10);
        assert!(y.abs() < 1e-10);
    }

    #[test]
    fn matrix_rotation_360() {
        let m = CameraMatrix::rotation(360.0);
        let (x, y) = m.apply_point(1.0, 0.0);
        assert!((x - 1.0).abs() < 1e-10);
        assert!(y.abs() < 1e-10);
    }

    #[test]
    fn matrix_multiply_identity() {
        let m = CameraMatrix::scaling(2.0, 3.0);
        let i = CameraMatrix::identity();
        let result = m.multiply(&i);
        assert_eq!(result, m);
    }

    #[test]
    fn matrix_multiply_translation_and_scale() {
        let t = CameraMatrix::translation(10.0, 20.0);
        let s = CameraMatrix::scaling(2.0, 3.0);
        let result = t.multiply(&s);
        let (x, y) = result.apply_point(5.0, 5.0);
        // Scale: (10, 15), Translate: (20, 35)
        assert!((x - 20.0).abs() < f64::EPSILON);
        assert!((y - 35.0).abs() < f64::EPSILON);
    }

    #[test]
    fn matrix_determinant_identity() {
        assert!((CameraMatrix::identity().determinant() - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn matrix_determinant_scale() {
        let m = CameraMatrix::scaling(2.0, 3.0);
        assert!((m.determinant() - 6.0).abs() < f64::EPSILON);
    }

    #[test]
    fn matrix_apply_point_identity() {
        let m = CameraMatrix::identity();
        let (x, y) = m.apply_point(3.0, 4.0);
        assert!((x - 3.0).abs() < f64::EPSILON);
        assert!((y - 4.0).abs() < f64::EPSILON);
    }

    #[test]
    fn matrix_from_state_identity() {
        // Default state is centered at [0.5, 0.5] — from_state includes translation
        let m = CameraMatrix::from_state(&CameraState::default());
        let expected = CameraMatrix::translation(0.5, 0.5);
        assert_eq!(m, expected);
    }

    #[test]
    fn matrix_from_state_zoom() {
        let state = CameraState::new([0.5, 0.5], 2.0, 0.0);
        let m = CameraMatrix::from_state(&state);
        // At position (0.5, 0.5) with zoom 2.0:
        // translate(0.5, 0.5) * rotate(0) * scale(2.0, 2.0)
        // = translate(0.5, 0.5) * scale(2.0, 2.0)
        // Apply to (0.0, 0.0): scale → (0, 0), translate → (0.5, 0.5)
        let (x, y) = m.apply_point(0.0, 0.0);
        assert!((x - 0.5).abs() < f64::EPSILON);
        assert!((y - 0.5).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // Validation helper tests
    // ------------------------------------------------------------------

    #[test]
    fn validate_position_value_valid() {
        assert!(validate_position_value(0.5, "x").is_ok());
        assert!(validate_position_value(0.0, "x").is_ok());
        assert!(validate_position_value(1.0, "x").is_ok());
        assert!(validate_position_value(-1.0, "x").is_ok());
    }

    #[test]
    fn validate_position_value_nan() {
        let result = validate_position_value(f64::NAN, "x");
        assert!(result.is_err());
        match result.unwrap_err() {
            CameraError::NaNValue { .. } => {}
            other => panic!("expected NaNValue, got {other:?}"),
        }
    }

    #[test]
    fn validate_position_value_infinity() {
        let result = validate_position_value(f64::INFINITY, "x");
        assert!(result.is_err());
        match result.unwrap_err() {
            CameraError::InfinityValue { .. } => {}
            other => panic!("expected InfinityValue, got {other:?}"),
        }
    }

    #[test]
    fn validate_zoom_value_valid() {
        assert!(validate_zoom_value(1.0).is_ok());
        assert!(validate_zoom_value(0.1).is_ok());
        assert!(validate_zoom_value(10.0).is_ok());
    }

    #[test]
    fn validate_zoom_value_too_low() {
        let result = validate_zoom_value(0.05);
        assert!(result.is_err());
    }

    #[test]
    fn validate_zoom_value_too_high() {
        let result = validate_zoom_value(15.0);
        assert!(result.is_err());
    }

    #[test]
    fn validate_rotation_value_valid() {
        assert!(validate_rotation_value(0.0).is_ok());
        assert!(validate_rotation_value(90.0).is_ok());
        assert!(validate_rotation_value(-90.0).is_ok());
        assert!(validate_rotation_value(360.0).is_ok());
        assert!(validate_rotation_value(-360.0).is_ok());
    }

    #[test]
    fn validate_rotation_value_too_high() {
        let result = validate_rotation_value(400.0);
        assert!(result.is_err());
    }

    #[test]
    fn validate_rotation_value_too_low() {
        let result = validate_rotation_value(-400.0);
        assert!(result.is_err());
    }

    #[test]
    fn validate_rotation_value_nan() {
        let result = validate_rotation_value(f64::NAN);
        assert!(result.is_err());
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_models_module() {
        let source = include_str!("models.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "models.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("models.rs");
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
                "models.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("models.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "models.rs must not contain println! in production code"
        );
    }
}
