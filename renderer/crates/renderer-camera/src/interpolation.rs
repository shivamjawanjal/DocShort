//! Deterministic interpolation for camera keyframes.
//!
//! The [`CameraInterpolation`] engine resolves camera state at any
//! point in time by finding surrounding keyframes and computing
//! interpolated values using linear interpolation.
//!
//! # Interpolation Rules
//!
//! 1. **Determinism** — identical input always produces identical output.
//! 2. **Clamping** — times before the first keyframe use the first
//!    keyframe's values; times after the last use the last keyframe's values.
//! 3. **Single keyframe** — returns the keyframe's values at any time.
//!
//! # Examples
//!
//! ```
//! use renderer_camera::interpolation::CameraInterpolation;
//! use renderer_camera::models::{CameraPath, CameraKeyframe, CameraMovementType};
//!
//! let path = CameraPath::new(
//!     CameraMovementType::Pan,
//!     vec![
//!         CameraKeyframe::new(0.0, [0.0, 0.0], 1.0, 0.0),
//!         CameraKeyframe::new(2.0, [1.0, 1.0], 1.0, 0.0),
//!     ],
//! );
//!
//! let state = CameraInterpolation::interpolate(&path, 1.0).unwrap();
//! assert!((state.position[0] - 0.5).abs() < 1e-10);
//! assert!((state.position[1] - 0.5).abs() < 1e-10);
//! ```

use crate::errors::CameraError;
use crate::models::{CameraKeyframe, CameraPath, CameraState};

/// The camera interpolation engine.
///
/// All methods are stateless and deterministic.
#[derive(Debug)]
pub struct CameraInterpolation;

impl CameraInterpolation {
    /// Interpolates the camera state at the given time.
    ///
    /// Returns the interpolated [`CameraState`] or an error if the
    /// path is invalid.
    ///
    /// # Arguments
    ///
    /// * `path` — The camera motion path.
    /// * `time` — Evaluation time in seconds.
    pub fn interpolate(path: &CameraPath, time: f64) -> Result<CameraState, CameraError> {
        let kfs = path.keyframes();

        if kfs.is_empty() {
            return Ok(CameraState::default());
        }

        // Single keyframe: return its values at any time
        if kfs.len() == 1 {
            return Ok(CameraState::new(
                kfs[0].position,
                kfs[0].zoom,
                kfs[0].rotation,
            ));
        }

        // Clamp to before first keyframe
        if time <= kfs[0].time {
            return Ok(CameraState::new(
                kfs[0].position,
                kfs[0].zoom,
                kfs[0].rotation,
            ));
        }

        // Clamp to after last keyframe
        if time >= kfs[kfs.len() - 1].time {
            let last = &kfs[kfs.len() - 1];
            return Ok(CameraState::new(last.position, last.zoom, last.rotation));
        }

        // Find the two surrounding keyframes
        let (kf_before, kf_after) =
            Self::find_bracketing_keyframes(kfs, time).ok_or_else(|| CameraError::Internal {
                message: "failed to find bracketing keyframes".into(),
            })?;

        // Compute normalized t
        let t = if (kf_after.time - kf_before.time).abs() < f64::EPSILON {
            0.0
        } else {
            (time - kf_before.time) / (kf_after.time - kf_before.time)
        };

        // Linear interpolation for all components
        let position = [
            lerp(kf_before.position[0], kf_after.position[0], t),
            lerp(kf_before.position[1], kf_after.position[1], t),
        ];
        let zoom = lerp(kf_before.zoom, kf_after.zoom, t);
        let rotation = lerp(kf_before.rotation, kf_after.rotation, t);

        Ok(CameraState::new(position, zoom, rotation))
    }

    /// Interpolates at a given frame number and FPS.
    pub fn interpolate_at_frame(
        path: &CameraPath,
        frame_number: u64,
        fps: f64,
    ) -> Result<CameraState, CameraError> {
        let time = frame_number as f64 / fps;
        Self::interpolate(path, time)
    }

    /// Interpolates for multiple time points in batch.
    ///
    /// Validates the path once and evaluates all time points.
    pub fn interpolate_many(
        path: &CameraPath,
        times: &[f64],
    ) -> Result<Vec<CameraState>, CameraError> {
        // Validate the path
        crate::validator::CameraValidator::validate_camera_path(path)?;

        times
            .iter()
            .map(|&time| Self::interpolate(path, time))
            .collect()
    }

    /// Finds the two keyframes that bracket the given time.
    fn find_bracketing_keyframes(
        kfs: &[CameraKeyframe],
        time: f64,
    ) -> Option<(&CameraKeyframe, &CameraKeyframe)> {
        if kfs.len() < 2 {
            return None;
        }

        for i in 0..kfs.len() - 1 {
            if time >= kfs[i].time && time <= kfs[i + 1].time {
                return Some((&kfs[i], &kfs[i + 1]));
            }
        }

        None
    }
}

/// Linear interpolation between two values.
fn lerp(a: f64, b: f64, t: f64) -> f64 {
    a + (b - a) * t
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::models::{CameraKeyframe, CameraMovementType};

    // ------------------------------------------------------------------
    // Helper
    // ------------------------------------------------------------------

    fn pan_path(start: [f64; 2], end: [f64; 2], duration: f64) -> CameraPath {
        CameraPath::new(
            CameraMovementType::Pan,
            vec![
                CameraKeyframe::new(0.0, start, 1.0, 0.0),
                CameraKeyframe::new(duration, end, 1.0, 0.0),
            ],
        )
    }

    // ------------------------------------------------------------------
    // Basic interpolation tests
    // ------------------------------------------------------------------

    #[test]
    fn interpolate_empty_path() {
        let path = CameraPath::new(CameraMovementType::Static, vec![]);
        let state = CameraInterpolation::interpolate(&path, 0.5).unwrap();
        assert_eq!(state, CameraState::default());
    }

    #[test]
    fn interpolate_single_keyframe() {
        let path = CameraPath::new(
            CameraMovementType::Static,
            vec![CameraKeyframe::new(0.0, [0.3, 0.7], 1.5, 45.0)],
        );
        let state = CameraInterpolation::interpolate(&path, 5.0).unwrap();
        assert!((state.position[0] - 0.3).abs() < f64::EPSILON);
        assert!((state.position[1] - 0.7).abs() < f64::EPSILON);
        assert!((state.zoom - 1.5).abs() < f64::EPSILON);
        assert!((state.rotation - 45.0).abs() < f64::EPSILON);
    }

    #[test]
    fn interpolate_at_start() {
        let path = pan_path([0.0, 0.0], [1.0, 1.0], 2.0);
        let state = CameraInterpolation::interpolate(&path, 0.0).unwrap();
        assert!((state.position[0]).abs() < f64::EPSILON);
        assert!((state.position[1]).abs() < f64::EPSILON);
    }

    #[test]
    fn interpolate_at_end() {
        let path = pan_path([0.0, 0.0], [1.0, 1.0], 2.0);
        let state = CameraInterpolation::interpolate(&path, 2.0).unwrap();
        assert!((state.position[0] - 1.0).abs() < f64::EPSILON);
        assert!((state.position[1] - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn interpolate_at_half() {
        let path = pan_path([0.0, 0.0], [1.0, 1.0], 2.0);
        let state = CameraInterpolation::interpolate(&path, 1.0).unwrap();
        assert!((state.position[0] - 0.5).abs() < 1e-10);
        assert!((state.position[1] - 0.5).abs() < 1e-10);
    }

    #[test]
    fn interpolate_clamp_before_start() {
        let path = pan_path([0.5, 0.5], [1.0, 1.0], 2.0);
        let state = CameraInterpolation::interpolate(&path, -1.0).unwrap();
        assert!((state.position[0] - 0.5).abs() < f64::EPSILON);
        assert!((state.position[1] - 0.5).abs() < f64::EPSILON);
    }

    #[test]
    fn interpolate_clamp_after_end() {
        let path = pan_path([0.0, 0.0], [0.5, 0.5], 2.0);
        let state = CameraInterpolation::interpolate(&path, 100.0).unwrap();
        assert!((state.position[0] - 0.5).abs() < f64::EPSILON);
        assert!((state.position[1] - 0.5).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // Zoom interpolation
    // ------------------------------------------------------------------

    #[test]
    fn interpolate_zoom() {
        let path = CameraPath::new(
            CameraMovementType::Zoom,
            vec![
                CameraKeyframe::new(0.0, [0.5, 0.5], 1.0, 0.0),
                CameraKeyframe::new(2.0, [0.5, 0.5], 2.0, 0.0),
            ],
        );
        let state = CameraInterpolation::interpolate(&path, 1.0).unwrap();
        assert!((state.zoom - 1.5).abs() < 1e-10);
    }

    // ------------------------------------------------------------------
    // Rotation interpolation
    // ------------------------------------------------------------------

    #[test]
    fn interpolate_rotation() {
        let path = CameraPath::new(
            CameraMovementType::Custom,
            vec![
                CameraKeyframe::new(0.0, [0.5, 0.5], 1.0, 0.0),
                CameraKeyframe::new(2.0, [0.5, 0.5], 1.0, 90.0),
            ],
        );
        let state = CameraInterpolation::interpolate(&path, 1.0).unwrap();
        assert!((state.rotation - 45.0).abs() < 1e-10);
    }

    // ------------------------------------------------------------------
    // Multi-property interpolation
    // ------------------------------------------------------------------

    #[test]
    fn interpolate_all_properties() {
        let path = CameraPath::new(
            CameraMovementType::Custom,
            vec![
                CameraKeyframe::new(0.0, [0.0, 0.0], 1.0, 0.0),
                CameraKeyframe::new(2.0, [1.0, 1.0], 2.0, 90.0),
            ],
        );
        let state = CameraInterpolation::interpolate(&path, 1.0).unwrap();
        assert!((state.position[0] - 0.5).abs() < 1e-10);
        assert!((state.position[1] - 0.5).abs() < 1e-10);
        assert!((state.zoom - 1.5).abs() < 1e-10);
        assert!((state.rotation - 45.0).abs() < 1e-10);
    }

    // ------------------------------------------------------------------
    // Multi-segment interpolation
    // ------------------------------------------------------------------

    #[test]
    fn interpolate_multi_segment() {
        let path = CameraPath::new(
            CameraMovementType::Pan,
            vec![
                CameraKeyframe::new(0.0, [0.0, 0.0], 1.0, 0.0),
                CameraKeyframe::new(1.0, [0.5, 0.0], 1.0, 0.0),
                CameraKeyframe::new(2.0, [1.0, 1.0], 1.0, 0.0),
            ],
        );
        // In first segment
        let state1 = CameraInterpolation::interpolate(&path, 0.5).unwrap();
        assert!((state1.position[0] - 0.25).abs() < 1e-10);
        // In second segment
        let state2 = CameraInterpolation::interpolate(&path, 1.5).unwrap();
        assert!((state2.position[0] - 0.75).abs() < 1e-10);
        assert!((state2.position[1] - 0.5).abs() < 1e-10);
    }

    #[test]
    fn interpolate_at_keyframe_boundary() {
        let path = CameraPath::new(
            CameraMovementType::Pan,
            vec![
                CameraKeyframe::new(0.0, [0.0, 0.0], 1.0, 0.0),
                CameraKeyframe::new(1.0, [0.5, 0.5], 1.0, 0.0),
                CameraKeyframe::new(2.0, [1.0, 1.0], 1.0, 0.0),
            ],
        );
        let state = CameraInterpolation::interpolate(&path, 1.0).unwrap();
        assert!((state.position[0] - 0.5).abs() < 1e-10);
        assert!((state.position[1] - 0.5).abs() < 1e-10);
    }

    // ------------------------------------------------------------------
    // interpolate_at_frame
    // ------------------------------------------------------------------

    #[test]
    fn interpolate_at_frame_zero() {
        let path = pan_path([0.0, 0.0], [1.0, 1.0], 1.0);
        let state = CameraInterpolation::interpolate_at_frame(&path, 0, 24.0).unwrap();
        assert!((state.position[0]).abs() < f64::EPSILON);
    }

    #[test]
    fn interpolate_at_frame_half() {
        let path = pan_path([0.0, 0.0], [1.0, 1.0], 1.0);
        let state = CameraInterpolation::interpolate_at_frame(&path, 12, 24.0).unwrap();
        assert!((state.position[0] - 0.5).abs() < 1e-10);
    }

    #[test]
    fn interpolate_at_frame_last() {
        let path = pan_path([0.0, 0.0], [1.0, 1.0], 1.0);
        let state = CameraInterpolation::interpolate_at_frame(&path, 24, 24.0).unwrap();
        assert!((state.position[0] - 1.0).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // Determinism tests
    // ------------------------------------------------------------------

    #[test]
    fn interpolation_deterministic() {
        let path = pan_path([0.0, 0.0], [1.0, 1.0], 2.0);
        for t in [0.0, 0.5, 1.0, 1.5, 2.0] {
            let r1 = CameraInterpolation::interpolate(&path, t).unwrap();
            let r2 = CameraInterpolation::interpolate(&path, t).unwrap();
            assert_eq!(r1, r2);
        }
    }

    #[test]
    fn interpolation_same_input_same_output_10x() {
        let path = pan_path([0.0, 0.0], [1.0, 1.0], 2.0);
        let reference = CameraInterpolation::interpolate(&path, 0.7).unwrap();
        for _ in 0..10 {
            let result = CameraInterpolation::interpolate(&path, 0.7).unwrap();
            assert_eq!(reference, result);
        }
    }

    // ------------------------------------------------------------------
    // interpolate_many tests
    // ------------------------------------------------------------------

    #[test]
    fn interpolate_many_matches_individual() {
        let path = pan_path([0.0, 0.0], [1.0, 1.0], 2.0);
        let times = vec![0.0, 0.5, 1.0, 1.5, 2.0];
        let batch = CameraInterpolation::interpolate_many(&path, &times).unwrap();
        assert_eq!(batch.len(), 5);

        for (i, &time) in times.iter().enumerate() {
            let individual = CameraInterpolation::interpolate(&path, time).unwrap();
            assert_eq!(batch[i], individual, "Mismatch at time {time}");
        }
    }

    #[test]
    fn interpolate_many_empty_times() {
        let path = pan_path([0.0, 0.0], [1.0, 1.0], 2.0);
        let results = CameraInterpolation::interpolate_many(&path, &[]).unwrap();
        assert!(results.is_empty());
    }

    // ------------------------------------------------------------------
    // Zero-duration keyframe
    // ------------------------------------------------------------------

    #[test]
    fn interpolate_zero_duration() {
        let path = CameraPath::new(
            CameraMovementType::Static,
            vec![
                CameraKeyframe::new(1.0, [0.3, 0.3], 1.0, 0.0),
                CameraKeyframe::new(1.0, [0.3, 0.3], 1.0, 0.0),
            ],
        );
        let state = CameraInterpolation::interpolate(&path, 1.0).unwrap();
        assert!((state.position[0] - 0.3).abs() < f64::EPSILON);
        assert!((state.position[1] - 0.3).abs() < f64::EPSILON);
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
    fn no_unwrap_in_production_code() {
        let source = include_str!("interpolation.rs");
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
                "interpolation.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("interpolation.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "interpolation.rs must not contain println! in production code"
        );
    }
}
