//! Camera motion presets.
//!
//! The [`CameraPresets`] module provides a registry of named camera
//! motion presets. Each preset defines a [`CameraPath`] that can be
//! resolved from an AITL camera motion type name.
//!
//! # Available Presets
//!
//! - `"static"` — No camera movement
//! - `"ken-burns-slow-in"` — Gradual zoom in
//! - `"ken-burns-slow-out"` — Gradual zoom out
//! - `"ken-burns-pan-right"` — Slow pan right
//! - `"ken-burns-pan-left"` — Slow pan left
//! - `"push-in"` — Faster zoom in
//! - `"push-out"` — Faster zoom out
//! - `"drift"` — Gentle diagonal drift
//!
//! # Examples
//!
//! ```
//! use renderer_camera::presets::CameraPresets;
//!
//! let names = CameraPresets::known_preset_names();
//! assert!(names.contains(&"ken-burns-slow-in"));
//! assert!(CameraPresets::is_known_preset("push-in"));
//! ```

use crate::errors::CameraError;
use crate::models::{CameraKeyframe, CameraMovementType, CameraPath};

/// Default zoom bounds.
const MIN_ZOOM: f64 = 1.0;
const MAX_ZOOM: f64 = 1.3;

/// Camera motion preset registry.
///
/// All methods are stateless and deterministic.
#[derive(Debug)]
pub struct CameraPresets;

/// All known preset names (sorted alphabetically).
const KNOWN_PRESETS: &[&str] = &[
    "drift",
    "ken-burns-pan-left",
    "ken-burns-pan-right",
    "ken-burns-slow-in",
    "ken-burns-slow-out",
    "push-in",
    "push-out",
    "static",
];

impl CameraPresets {
    /// Returns true if the given name is a known preset.
    pub fn is_known_preset(name: &str) -> bool {
        KNOWN_PRESETS.contains(&name.trim())
    }

    /// Returns all known preset names.
    pub fn known_preset_names() -> &'static [&'static str] {
        KNOWN_PRESETS
    }

    /// Resolves a preset name into a [`CameraPath`].
    ///
    /// The path is constructed with default parameters (1s duration,
    /// 24fps).
    ///
    /// # Arguments
    ///
    /// * `name` — The preset name.
    /// * `duration` — Total duration in seconds.
    /// * `fps` — Frames per second.
    ///
    /// # Errors
    ///
    /// Returns [`CameraError::UnknownPreset`] if the name is not recognized.
    pub fn resolve(name: &str, duration: f64, fps: f64) -> Result<CameraPath, CameraError> {
        let trimmed = name.trim();

        if trimmed.is_empty() || trimmed == "static" {
            return Ok(Self::static_preset());
        }

        if !Self::is_known_preset(trimmed) {
            return Err(CameraError::UnknownPreset(trimmed.to_owned()));
        }

        let total_frames = (duration * fps) as u64;
        let _ = total_frames; // Used for reference but path is time-based

        match trimmed {
            "ken-burns-slow-in" => Ok(Self::ken_burns_slow_in(duration)),
            "ken-burns-slow-out" => Ok(Self::ken_burns_slow_out(duration)),
            "ken-burns-pan-right" => Ok(Self::ken_burns_pan_right(duration)),
            "ken-burns-pan-left" => Ok(Self::ken_burns_pan_left(duration)),
            "push-in" => Ok(Self::push_in(duration)),
            "push-out" => Ok(Self::push_out(duration)),
            "drift" => Ok(Self::drift(duration)),
            _ => Err(CameraError::UnknownPreset(trimmed.to_owned())),
        }
    }

    /// Static camera — no movement.
    pub fn static_preset() -> CameraPath {
        CameraPath::new(
            CameraMovementType::Static,
            vec![CameraKeyframe::new(0.0, [0.5, 0.5], 1.0, 0.0)],
        )
    }

    /// Ken Burns slow-in — gradual zoom in from 1.0 to 1.3.
    pub fn ken_burns_slow_in(duration: f64) -> CameraPath {
        CameraPath::new(
            CameraMovementType::Zoom,
            vec![
                CameraKeyframe::new(0.0, [0.5, 0.5], MIN_ZOOM, 0.0),
                CameraKeyframe::new(duration, [0.5, 0.5], MAX_ZOOM, 0.0),
            ],
        )
    }

    /// Ken Burns slow-out — gradual zoom out from 1.3 to 1.0.
    pub fn ken_burns_slow_out(duration: f64) -> CameraPath {
        CameraPath::new(
            CameraMovementType::Zoom,
            vec![
                CameraKeyframe::new(0.0, [0.5, 0.5], MAX_ZOOM, 0.0),
                CameraKeyframe::new(duration, [0.5, 0.5], MIN_ZOOM, 0.0),
            ],
        )
    }

    /// Ken Burns pan-right — slow horizontal pan right.
    pub fn ken_burns_pan_right(duration: f64) -> CameraPath {
        CameraPath::new(
            CameraMovementType::Pan,
            vec![
                CameraKeyframe::new(0.0, [0.4, 0.5], 1.0, 0.0),
                CameraKeyframe::new(duration, [0.6, 0.5], 1.0, 0.0),
            ],
        )
    }

    /// Ken Burns pan-left — slow horizontal pan left.
    pub fn ken_burns_pan_left(duration: f64) -> CameraPath {
        CameraPath::new(
            CameraMovementType::Pan,
            vec![
                CameraKeyframe::new(0.0, [0.6, 0.5], 1.0, 0.0),
                CameraKeyframe::new(duration, [0.4, 0.5], 1.0, 0.0),
            ],
        )
    }

    /// Push-in — faster zoom in (1.0 to 1.3 in shorter time).
    pub fn push_in(duration: f64) -> CameraPath {
        CameraPath::new(
            CameraMovementType::Zoom,
            vec![
                CameraKeyframe::new(0.0, [0.5, 0.5], MIN_ZOOM, 0.0),
                CameraKeyframe::new(duration, [0.5, 0.5], MAX_ZOOM, 0.0),
            ],
        )
    }

    /// Push-out — faster zoom out (1.3 to 1.0).
    pub fn push_out(duration: f64) -> CameraPath {
        CameraPath::new(
            CameraMovementType::Zoom,
            vec![
                CameraKeyframe::new(0.0, [0.5, 0.5], MAX_ZOOM, 0.0),
                CameraKeyframe::new(duration, [0.5, 0.5], MIN_ZOOM, 0.0),
            ],
        )
    }

    /// Drift — gentle diagonal drift.
    pub fn drift(duration: f64) -> CameraPath {
        CameraPath::new(
            CameraMovementType::Custom,
            vec![
                CameraKeyframe::new(0.0, [0.45, 0.45], 1.0, 0.0),
                CameraKeyframe::new(duration, [0.55, 0.55], 1.05, 5.0),
            ],
        )
    }
}

/// Returns true if the given name is a known preset.
pub fn is_known_preset(name: &str) -> bool {
    CameraPresets::is_known_preset(name)
}

#[cfg(test)]
mod tests {
    use super::*;

    // ------------------------------------------------------------------
    // Preset registry tests
    // ------------------------------------------------------------------

    #[test]
    fn known_preset_names_are_sorted() {
        let names = CameraPresets::known_preset_names();
        let mut sorted = names.to_vec();
        sorted.sort();
        assert_eq!(names, sorted.as_slice());
    }

    #[test]
    fn registry_contains_all_8_presets() {
        let names = CameraPresets::known_preset_names();
        assert_eq!(names.len(), 8);
    }

    #[test]
    fn is_known_preset_returns_true_for_valid() {
        assert!(CameraPresets::is_known_preset("ken-burns-slow-in"));
        assert!(CameraPresets::is_known_preset("push-in"));
        assert!(CameraPresets::is_known_preset("static"));
        assert!(CameraPresets::is_known_preset("drift"));
    }

    #[test]
    fn is_known_preset_returns_false_for_invalid() {
        assert!(!CameraPresets::is_known_preset("spring"));
        assert!(!CameraPresets::is_known_preset(""));
        assert!(!CameraPresets::is_known_preset("unknown"));
    }

    // ------------------------------------------------------------------
    // Preset resolution tests
    // ------------------------------------------------------------------

    #[test]
    fn resolve_static_returns_static_preset() {
        let path = CameraPresets::resolve("static", 2.0, 24.0).unwrap();
        assert_eq!(path.movement_type(), CameraMovementType::Static);
        assert_eq!(path.keyframe_count(), 1);
    }

    #[test]
    fn resolve_empty_returns_static_preset() {
        let path = CameraPresets::resolve("", 2.0, 24.0).unwrap();
        assert_eq!(path.movement_type(), CameraMovementType::Static);
    }

    #[test]
    fn resolve_unknown_preset_returns_error() {
        let result = CameraPresets::resolve("spring", 2.0, 24.0);
        assert!(result.is_err());
        match result.unwrap_err() {
            CameraError::UnknownPreset(name) => assert_eq!(name, "spring"),
            other => panic!("expected UnknownPreset, got {other:?}"),
        }
    }

    #[test]
    fn resolve_all_known_presets() {
        let names = [
            "ken-burns-slow-in",
            "ken-burns-slow-out",
            "ken-burns-pan-right",
            "ken-burns-pan-left",
            "push-in",
            "push-out",
            "drift",
            "static",
        ];
        for name in &names {
            let result = CameraPresets::resolve(name, 2.0, 24.0);
            assert!(
                result.is_ok(),
                "preset '{name}' should resolve: {:?}",
                result.unwrap_err()
            );
        }
    }

    #[test]
    fn resolve_whitespace_returns_static() {
        let path = CameraPresets::resolve("   ", 2.0, 24.0).unwrap();
        assert_eq!(path.movement_type(), CameraMovementType::Static);
    }

    // ------------------------------------------------------------------
    // Individual preset tests
    // ------------------------------------------------------------------

    #[test]
    fn ken_burns_slow_in_path() {
        let path = CameraPresets::ken_burns_slow_in(3.0);
        assert_eq!(path.movement_type(), CameraMovementType::Zoom);
        assert_eq!(path.keyframe_count(), 2);
        let kfs = path.keyframes();
        assert!((kfs[0].zoom - 1.0).abs() < f64::EPSILON);
        assert!((kfs[1].zoom - 1.3).abs() < f64::EPSILON);
    }

    #[test]
    fn ken_burns_slow_out_path() {
        let path = CameraPresets::ken_burns_slow_out(3.0);
        let kfs = path.keyframes();
        assert!((kfs[0].zoom - 1.3).abs() < f64::EPSILON);
        assert!((kfs[1].zoom - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn ken_burns_pan_right_path() {
        let path = CameraPresets::ken_burns_pan_right(3.0);
        assert_eq!(path.movement_type(), CameraMovementType::Pan);
        let kfs = path.keyframes();
        assert!((kfs[0].position[0] - 0.4).abs() < f64::EPSILON);
        assert!((kfs[1].position[0] - 0.6).abs() < f64::EPSILON);
    }

    #[test]
    fn ken_burns_pan_left_path() {
        let path = CameraPresets::ken_burns_pan_left(3.0);
        let kfs = path.keyframes();
        assert!((kfs[0].position[0] - 0.6).abs() < f64::EPSILON);
        assert!((kfs[1].position[0] - 0.4).abs() < f64::EPSILON);
    }

    #[test]
    fn push_in_path() {
        let path = CameraPresets::push_in(2.0);
        assert_eq!(path.movement_type(), CameraMovementType::Zoom);
    }

    #[test]
    fn push_out_path() {
        let path = CameraPresets::push_out(2.0);
        assert_eq!(path.movement_type(), CameraMovementType::Zoom);
    }

    #[test]
    fn drift_path() {
        let path = CameraPresets::drift(3.0);
        assert_eq!(path.movement_type(), CameraMovementType::Custom);
        assert_eq!(path.keyframe_count(), 2);
    }

    #[test]
    fn preset_deterministic() {
        let p1 = CameraPresets::resolve("ken-burns-slow-in", 3.0, 24.0).unwrap();
        let p2 = CameraPresets::resolve("ken-burns-slow-in", 3.0, 24.0).unwrap();
        assert_eq!(p1, p2);
    }

    // ------------------------------------------------------------------
    // is_known_preset function
    // ------------------------------------------------------------------

    #[test]
    fn is_known_preset_function() {
        assert!(is_known_preset("static"));
        assert!(is_known_preset("push-in"));
        assert!(!is_known_preset("invalid"));
    }

    // ------------------------------------------------------------------
    // Constants tests
    // ------------------------------------------------------------------

    #[test]
    fn constants_have_expected_values() {
        assert!((MIN_ZOOM - 1.0).abs() < f64::EPSILON);
        assert!((MAX_ZOOM - 1.3).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_presets_module() {
        let source = include_str!("presets.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "presets.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("presets.rs");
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
                "presets.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("presets.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "presets.rs must not contain println! in production code"
        );
    }
}
