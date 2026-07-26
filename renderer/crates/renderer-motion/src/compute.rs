//! Transform computation — converts CameraMotion + frame into Transform.
//!
//! This module provides the primary entry point for the rendering pipeline:
//! [`compute_frame_transform()`]. Given an AITL [`CameraMotion`] definition,
//! a frame index, total frame count, and FPS, it produces the [`Transform`]
//! that should be applied to the source image for that frame.
//!
//! # Pipeline Position
//!
//! ```text
//! CameraMotion → resolve_motion() → Vec<Animation>
//!                                  ↓
//!                           MotionEngine::evaluate(time)
//!                                  ↓
//!                              Transform
//! ```
//!
//! # Determinism
//!
//! All functions in this module are pure and deterministic. Given identical
//! inputs, they always produce identical outputs on any platform.

use renderer_core::project::CameraMotion;

use crate::animation::Animation;
use crate::error::MotionError;
use crate::motion::MotionEngine;
use crate::presets::resolve_motion;
use crate::transform::Transform;

/// Convert frame_index to normalized time `[0.0, 1.0]`.
///
/// Maps `frame_index` within `[0, total_frames]` to `[0.0, 1.0]`.
/// Frames beyond `total_frames` are clamped to `1.0`.
/// If `total_frames == 0`, returns `0.0`.
///
/// # Examples
///
/// ```text
/// frame_to_normalized_time(0, 720)   == 0.0
/// frame_to_normalized_time(360, 720) == 0.5
/// frame_to_normalized_time(720, 720) == 1.0
/// frame_to_normalized_time(800, 720) == 1.0  // clamped
/// frame_to_normalized_time(0, 0)     == 0.0
/// ```
pub fn frame_to_normalized_time(frame_index: u64, total_frames: u64) -> f64 {
    if total_frames == 0 {
        return 0.0;
    }
    (frame_index as f64 / total_frames as f64).min(1.0)
}

/// Resolve a [`CameraMotion`] to a list of [`Animation`] objects.
///
/// This is a thin delegation to [`crate::presets::resolve_motion()`],
/// provided as a named function for clarity in the compute pipeline.
///
/// # Arguments
///
/// * `motion` — The AITL camera motion definition.
/// * `total_frames` — Total frames in this segment.
/// * `fps` — Frames per second from render config.
///
/// # Returns
///
/// A vector of `Animation` objects. Empty vector means static (no motion).
///
/// # Errors
///
/// Returns `MotionError` if the motion definition is invalid.
pub fn resolve_camera_motion_1(
    motion: &CameraMotion,
    total_frames: u64,
    fps: u32,
) -> Result<Vec<Animation>, MotionError> {
    resolve_motion(motion, total_frames, fps)
}

/// Compute the motion transform for a single frame.
///
/// This is the primary entry point for the rendering pipeline. Given a
/// [`CameraMotion`] definition, the current frame index, and the total
/// frame count, it returns the [`Transform`] that should be applied to
/// the source image for this frame.
///
/// # Arguments
///
/// * `motion` — Camera motion definition from AITL segment.
/// * `frame_index` — Current frame (0-based).
/// * `total_frames` — Total frames in this segment.
/// * `fps` — Frames per second (from render config).
///
/// # Returns
///
/// A [`Transform`] representing the motion state at this frame. The
/// transform is in normalized coordinates relative to the image center.
///
/// # Edge Cases
///
/// * `total_frames == 0` → returns identity transform (no error).
/// * `frame_index > total_frames` → clamped to last frame.
/// * `fps == 0` → time defaults to 0.0 (start of animation).
/// * `motion_type == "static"` or empty → returns identity transform.
/// * Unknown preset with no keyframes → returns `MotionError::UnknownPreset`.
///
/// # Errors
///
/// Returns [`MotionError`] if the motion definition is invalid, contains
/// unknown presets, or has keyframes out of order.
///
/// # Determinism
///
/// This function is pure and deterministic. Given identical inputs,
/// it always returns identical outputs on any platform.
///
/// # Examples
///
/// ```ignore
/// use renderer_motion::compute::compute_frame_transform;
/// use renderer_core::project::CameraMotion;
///
/// let motion = CameraMotion {
///     motion_type: "ken-burns-slow-in".into(),
///     easing: None,
///     keyframes: None,
/// };
/// let transform = compute_frame_transform(&motion, 360, 720, 24)?;
/// assert!(transform.scale_x >= 1.0);
/// ```
pub fn compute_frame_transform(
    motion: &CameraMotion,
    frame_index: u64,
    total_frames: u64,
    fps: u32,
) -> Result<Transform, MotionError> {
    // Edge case: zero total frames → identity (no motion possible)
    if total_frames == 0 {
        return Ok(Transform::default());
    }

    // Resolve motion to animations via the preset registry
    let animations = resolve_camera_motion_1(motion, total_frames, fps)?;

    // Empty animations (static/empty) → identity
    if animations.is_empty() {
        return Ok(Transform::default());
    }

    // Clamp frame_index to valid range
    let clamped_frame = frame_index.min(total_frames);

    // Convert frame to time in seconds
    let time_secs = if fps > 0 {
        clamped_frame as f64 / fps as f64
    } else {
        0.0
    };

    // Evaluate animations at this time
    MotionEngine::evaluate(&animations, time_secs)
}

// ==========================================================================
// Tests
// ==========================================================================

#[cfg(test)]
mod tests {
    use super::*;
    use renderer_core::project::{CameraKeyframe, CameraMotion, RationalTime};

    // ------------------------------------------------------------------
    // Helpers
    // ------------------------------------------------------------------

    fn make_camera_motion(motion_type: &str) -> CameraMotion {
        CameraMotion {
            motion_type: motion_type.to_owned(),
            easing: None,
            keyframes: None,
        }
    }

    fn make_camera_motion_with_keyframes(keyframes: Vec<CameraKeyframe>) -> CameraMotion {
        CameraMotion {
            motion_type: "custom".to_owned(),
            easing: None,
            keyframes: Some(keyframes),
        }
    }

    fn make_keyframe(time_secs: f64, x: f64, y: f64, zoom: f64, rotation: f64) -> CameraKeyframe {
        CameraKeyframe {
            time: RationalTime {
                value: time_secs,
                rate: 1.0,
            },
            position: [x, y],
            zoom,
            rotation,
        }
    }

    // ==================================================================
    // frame_to_normalized_time tests
    // ==================================================================

    #[test]
    fn frame_to_normalized_time_at_zero() {
        assert!((frame_to_normalized_time(0, 720) - 0.0).abs() < f64::EPSILON);
    }

    #[test]
    fn frame_to_normalized_time_at_midpoint() {
        assert!((frame_to_normalized_time(360, 720) - 0.5).abs() < 1e-10);
    }

    #[test]
    fn frame_to_normalized_time_at_end() {
        assert!((frame_to_normalized_time(720, 720) - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn frame_to_normalized_time_beyond_end_clamps() {
        assert!((frame_to_normalized_time(800, 720) - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn frame_to_normalized_time_far_beyond_end_clamps() {
        assert!((frame_to_normalized_time(999999, 720) - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn frame_to_normalized_time_zero_total_frames() {
        assert!((frame_to_normalized_time(0, 0) - 0.0).abs() < f64::EPSILON);
    }

    #[test]
    fn frame_to_normalized_time_single_frame_at_zero() {
        assert!((frame_to_normalized_time(0, 1) - 0.0).abs() < f64::EPSILON);
    }

    #[test]
    fn frame_to_normalized_time_single_frame_at_one() {
        assert!((frame_to_normalized_time(1, 1) - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn frame_to_normalized_time_quarter() {
        let val = frame_to_normalized_time(180, 720);
        assert!((val - 0.25).abs() < 1e-10);
    }

    #[test]
    fn frame_to_normalized_time_three_quarter() {
        let val = frame_to_normalized_time(540, 720);
        assert!((val - 0.75).abs() < 1e-10);
    }

    // ==================================================================
    // resolve_camera_motion_1 tests
    // ==================================================================

    #[test]
    fn resolve_camera_motion_1_delegates_to_resolve_motion() {
        let motion = make_camera_motion("push-in");
        let anims = resolve_camera_motion_1(&motion, 720, 24).unwrap();
        assert_eq!(anims.len(), 1);
        assert_eq!(anims[0].keyframe_count(), 2);
    }

    #[test]
    fn resolve_camera_motion_1_unknown_preset_returns_error() {
        let motion = make_camera_motion("nonexistent");
        let result = resolve_camera_motion_1(&motion, 720, 24);
        assert!(result.is_err());
    }

    #[test]
    fn resolve_camera_motion_1_static_returns_empty() {
        let motion = make_camera_motion("static");
        let anims = resolve_camera_motion_1(&motion, 720, 24).unwrap();
        assert!(anims.is_empty());
    }

    // ==================================================================
    // compute_frame_transform: all 8 presets at frame 0, mid, last
    // ==================================================================

    #[test]
    fn compute_ken_burns_slow_in_frame_0() {
        let motion = make_camera_motion("ken-burns-slow-in");
        let t = compute_frame_transform(&motion, 0, 720, 24).unwrap();
        // At frame 0: scale should be identity (1.0)
        assert!((t.scale_x - 1.0).abs() < 1e-10);
        assert!((t.scale_y - 1.0).abs() < 1e-10);
    }

    #[test]
    fn compute_ken_burns_slow_in_frame_mid() {
        let motion = make_camera_motion("ken-burns-slow-in");
        let t = compute_frame_transform(&motion, 360, 720, 24).unwrap();
        // At mid-frame: scale should be between 1.0 and 1.15
        assert!(t.scale_x > 1.0);
        assert!(t.scale_x < 1.15);
    }

    #[test]
    fn compute_ken_burns_slow_in_frame_last() {
        let motion = make_camera_motion("ken-burns-slow-in");
        let t = compute_frame_transform(&motion, 720, 720, 24).unwrap();
        // At last frame: scale should be 1.15
        assert!((t.scale_x - 1.15).abs() < 1e-10);
        assert!((t.scale_y - 1.15).abs() < 1e-10);
    }

    #[test]
    fn compute_ken_burns_slow_out_frame_0() {
        let motion = make_camera_motion("ken-burns-slow-out");
        let t = compute_frame_transform(&motion, 0, 720, 24).unwrap();
        assert!((t.scale_x - 1.15).abs() < 1e-10);
    }

    #[test]
    fn compute_ken_burns_slow_out_frame_last() {
        let motion = make_camera_motion("ken-burns-slow-out");
        let t = compute_frame_transform(&motion, 720, 720, 24).unwrap();
        assert!((t.scale_x - 1.0).abs() < 1e-10);
    }

    #[test]
    fn compute_ken_burns_pan_right_frame_0() {
        let motion = make_camera_motion("ken-burns-pan-right");
        let t = compute_frame_transform(&motion, 0, 720, 24).unwrap();
        assert!((t.translate_x).abs() < 1e-10);
    }

    #[test]
    fn compute_ken_burns_pan_right_frame_last() {
        let motion = make_camera_motion("ken-burns-pan-right");
        let t = compute_frame_transform(&motion, 720, 720, 24).unwrap();
        assert!((t.translate_x - 0.1).abs() < 1e-10);
    }

    #[test]
    fn compute_ken_burns_pan_left_frame_0() {
        let motion = make_camera_motion("ken-burns-pan-left");
        let t = compute_frame_transform(&motion, 0, 720, 24).unwrap();
        assert!((t.translate_x).abs() < 1e-10);
    }

    #[test]
    fn compute_ken_burns_pan_left_frame_last() {
        let motion = make_camera_motion("ken-burns-pan-left");
        let t = compute_frame_transform(&motion, 720, 720, 24).unwrap();
        assert!((t.translate_x - (-0.1)).abs() < 1e-10);
    }

    #[test]
    fn compute_push_in_frame_0() {
        let motion = make_camera_motion("push-in");
        let t = compute_frame_transform(&motion, 0, 720, 24).unwrap();
        assert!((t.scale_x - 1.0).abs() < 1e-10);
    }

    #[test]
    fn compute_push_in_frame_last() {
        let motion = make_camera_motion("push-in");
        let t = compute_frame_transform(&motion, 720, 720, 24).unwrap();
        assert!((t.scale_x - 1.3).abs() < 1e-10);
    }

    #[test]
    fn compute_push_out_frame_0() {
        let motion = make_camera_motion("push-out");
        let t = compute_frame_transform(&motion, 0, 720, 24).unwrap();
        assert!((t.scale_x - 1.3).abs() < 1e-10);
    }

    #[test]
    fn compute_push_out_frame_last() {
        let motion = make_camera_motion("push-out");
        let t = compute_frame_transform(&motion, 720, 720, 24).unwrap();
        assert!((t.scale_x - 1.0).abs() < 1e-10);
    }

    #[test]
    fn compute_drift_frame_0() {
        let motion = make_camera_motion("drift");
        let t = compute_frame_transform(&motion, 0, 720, 24).unwrap();
        assert!((t.translate_x).abs() < 1e-10);
        assert!((t.translate_y).abs() < 1e-10);
    }

    #[test]
    fn compute_drift_frame_last() {
        let motion = make_camera_motion("drift");
        let t = compute_frame_transform(&motion, 720, 720, 24).unwrap();
        assert!((t.translate_x - 0.05).abs() < 1e-10);
        assert!((t.translate_y - 0.03).abs() < 1e-10);
    }

    #[test]
    fn compute_static_frame_0() {
        let motion = make_camera_motion("static");
        let t = compute_frame_transform(&motion, 0, 720, 24).unwrap();
        assert_eq!(t, Transform::default());
    }

    #[test]
    fn compute_static_frame_mid() {
        let motion = make_camera_motion("static");
        let t = compute_frame_transform(&motion, 360, 720, 24).unwrap();
        assert_eq!(t, Transform::default());
    }

    #[test]
    fn compute_static_frame_last() {
        let motion = make_camera_motion("static");
        let t = compute_frame_transform(&motion, 720, 720, 24).unwrap();
        assert_eq!(t, Transform::default());
    }

    // ==================================================================
    // compute_frame_transform: CameraMotion.1 keyframe support (AC-2)
    // ==================================================================

    #[test]
    fn compute_keyframe_motion_at_start() {
        let keyframes = vec![
            make_keyframe(0.0, 0.0, 0.0, 1.0, 0.0),
            make_keyframe(1.0, 0.1, 0.05, 1.2, 15.0),
        ];
        let motion = make_camera_motion_with_keyframes(keyframes);
        let t = compute_frame_transform(&motion, 0, 720, 24).unwrap();
        // At frame 0: start values
        assert!((t.translate_x).abs() < 1e-10);
        assert!((t.scale_x - 1.0).abs() < 1e-10);
    }

    #[test]
    fn compute_keyframe_motion_at_end() {
        let keyframes = vec![
            make_keyframe(0.0, 0.0, 0.0, 1.0, 0.0),
            make_keyframe(1.0, 0.1, 0.05, 1.2, 15.0),
        ];
        let motion = make_camera_motion_with_keyframes(keyframes);
        let t = compute_frame_transform(&motion, 720, 720, 24).unwrap();
        // At last frame: end values
        assert!((t.translate_x - 0.1).abs() < 1e-10);
        assert!((t.translate_y - 0.05).abs() < 1e-10);
        assert!((t.scale_x - 1.2).abs() < 1e-10);
    }

    #[test]
    fn compute_keyframe_motion_at_midpoint() {
        // Keyframes at RationalTime 0.0 and 30.0 seconds (full segment)
        let keyframes = vec![
            make_keyframe(0.0, 0.0, 0.0, 1.0, 0.0),
            make_keyframe(30.0, 0.2, 0.0, 1.0, 0.0),
        ];
        let motion = make_camera_motion_with_keyframes(keyframes);
        let t = compute_frame_transform(&motion, 360, 720, 24).unwrap();
        // At midpoint: interpolate to 0.5 → translate_x = 0.1
        assert!((t.translate_x - 0.1).abs() < 1e-10);
    }

    // ==================================================================
    // compute_frame_transform: edge cases
    // ==================================================================

    #[test]
    fn compute_zero_total_frames_returns_identity() {
        let motion = make_camera_motion("push-in");
        let t = compute_frame_transform(&motion, 100, 0, 24).unwrap();
        assert_eq!(t, Transform::default());
    }

    #[test]
    fn compute_frame_beyond_total_clamps() {
        let motion = make_camera_motion("push-in");
        let t = compute_frame_transform(&motion, 999, 720, 24).unwrap();
        // Clamped to frame 720 → end of animation
        assert!((t.scale_x - 1.3).abs() < 1e-10);
    }

    #[test]
    fn compute_zero_fps_fallback() {
        let motion = make_camera_motion("push-in");
        let t = compute_frame_transform(&motion, 360, 720, 0).unwrap();
        // fps=0 → time=0 → start of animation
        assert!((t.scale_x - 1.0).abs() < 1e-10);
    }

    #[test]
    fn compute_single_frame_segment() {
        let motion = make_camera_motion("push-in");
        let t = compute_frame_transform(&motion, 0, 1, 24).unwrap();
        // Single frame: both frame 0 and frame 1 map to identity/end
        assert!(t.scale_x >= 1.0);
    }

    #[test]
    fn compute_unknown_preset_returns_error() {
        let motion = make_camera_motion("nonexistent");
        let result = compute_frame_transform(&motion, 0, 720, 24);
        assert!(result.is_err());
        match result.unwrap_err() {
            MotionError::UnknownPreset(name) => assert_eq!(name, "nonexistent"),
            other => panic!("expected UnknownPreset, got {other:?}"),
        }
    }

    #[test]
    fn compute_empty_keyframes_returns_identity() {
        let motion = CameraMotion {
            motion_type: "custom".to_owned(),
            easing: None,
            keyframes: Some(vec![]),
        };
        let t = compute_frame_transform(&motion, 0, 720, 24).unwrap();
        assert_eq!(t, Transform::default());
    }

    #[test]
    fn compute_empty_motion_type_returns_identity() {
        let motion = make_camera_motion("");
        let t = compute_frame_transform(&motion, 0, 720, 24).unwrap();
        assert_eq!(t, Transform::default());
    }

    #[test]
    fn compute_whitespace_motion_type_returns_identity() {
        let motion = make_camera_motion("  ");
        let t = compute_frame_transform(&motion, 0, 720, 24).unwrap();
        assert_eq!(t, Transform::default());
    }

    // ==================================================================
    // Determinism tests
    // ==================================================================

    #[test]
    fn compute_deterministic_100_calls() {
        let motion = make_camera_motion("ken-burns-slow-in");
        let reference = compute_frame_transform(&motion, 360, 720, 24).unwrap();
        for i in 0..100 {
            let t = compute_frame_transform(&motion, 360, 720, 24).unwrap();
            assert_eq!(reference, t, "Call {i} produced different transform");
        }
    }

    #[test]
    fn compute_cross_frame_monotonic_scale() {
        // push-in should produce monotonically increasing scale
        let motion = make_camera_motion("push-in");
        let mut prev_scale = 0.0;
        for frame in 0..=720u64 {
            let t = compute_frame_transform(&motion, frame, 720, 24).unwrap();
            assert!(
                t.scale_x >= prev_scale,
                "scale not monotonic at frame {frame}"
            );
            prev_scale = t.scale_x;
        }
    }

    #[test]
    fn compute_cross_frame_monotonic_pan_right() {
        let motion = make_camera_motion("ken-burns-pan-right");
        let mut prev_x = -1.0;
        for frame in 0..=720u64 {
            let t = compute_frame_transform(&motion, frame, 720, 24).unwrap();
            assert!(
                t.translate_x >= prev_x,
                "translate_x not monotonic at frame {frame}"
            );
            prev_x = t.translate_x;
        }
    }

    // ==================================================================
    // evaluate_many tests
    // ==================================================================

    #[test]
    fn evaluate_many_empty_animations_returns_all_identity() {
        let times: Vec<f64> = (0..10).map(|i| i as f64 * 0.1).collect();
        let results = MotionEngine::evaluate_many(&[], &times).unwrap();
        assert_eq!(results.len(), 10);
        for t in &results {
            assert_eq!(*t, Transform::default());
        }
    }

    #[test]
    fn evaluate_many_batch_matches_individual() {
        use crate::animation::{Animation, AnimationType};
        use crate::keyframe::{Keyframe, KeyframeProperty};

        let animations = vec![Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        )];

        let times: Vec<f64> = (0..=24).map(|i| i as f64 * (1.0 / 24.0)).collect();
        let batch_results = MotionEngine::evaluate_many(&animations, &times).unwrap();

        for (i, &time) in times.iter().enumerate() {
            let individual = MotionEngine::evaluate(&animations, time).unwrap();
            assert_eq!(
                batch_results[i], individual,
                "Mismatch at time {time} (index {i})"
            );
        }
    }

    #[test]
    fn evaluate_many_720_frames() {
        use crate::animation::{Animation, AnimationType};
        use crate::keyframe::{Keyframe, KeyframeProperty};

        let animations = vec![Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(30.0, KeyframeProperty::Opacity(1.0)),
            ],
        )];

        let times: Vec<f64> = (0..720).map(|i| i as f64 / 24.0).collect();
        let results = MotionEngine::evaluate_many(&animations, &times).unwrap();
        assert_eq!(results.len(), 720);

        // First frame: opacity near 0
        assert!(results[0].opacity.abs() < 1e-10);
        // Last frame (719): time = 719/24 ≈ 29.9583s, animation ends at 30.0s.
        // Interpolation at 29.9583: opacity ≈ 29.9583/30.0 ≈ 0.9986
        assert!((results[719].opacity - 29.958333333333335_f64 / 30.0).abs() < 1e-10);
    }

    #[test]
    fn evaluate_many_deterministic() {
        use crate::animation::{Animation, AnimationType};
        use crate::keyframe::{Keyframe, KeyframeProperty};

        let animations = vec![
            Animation::new(
                AnimationType::Linear,
                vec![
                    Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                    Keyframe::new(10.0, KeyframeProperty::Opacity(1.0)),
                ],
            ),
            Animation::new(
                AnimationType::Linear,
                vec![
                    Keyframe::new(0.0, KeyframeProperty::Rotation(0.0)),
                    Keyframe::new(10.0, KeyframeProperty::Rotation(360.0)),
                ],
            ),
        ];

        let times: Vec<f64> = vec![0.0, 1.0, 2.5, 5.0, 7.5, 10.0];
        let r1 = MotionEngine::evaluate_many(&animations, &times).unwrap();
        let r2 = MotionEngine::evaluate_many(&animations, &times).unwrap();
        for (i, (a, b)) in r1.iter().zip(r2.iter()).enumerate() {
            assert_eq!(a, b, "Non-deterministic at index {i}");
        }
    }

    #[test]
    fn evaluate_many_single_time() {
        use crate::animation::{Animation, AnimationType};
        use crate::keyframe::{Keyframe, KeyframeProperty};

        let animations = vec![Animation::new(
            AnimationType::Linear,
            vec![
                Keyframe::new(0.0, KeyframeProperty::Opacity(0.0)),
                Keyframe::new(1.0, KeyframeProperty::Opacity(1.0)),
            ],
        )];

        let results = MotionEngine::evaluate_many(&animations, &[0.5]).unwrap();
        assert_eq!(results.len(), 1);
        assert!((results[0].opacity - 0.5).abs() < 1e-10);
    }

    // ==================================================================
    // Integration: compute_frame_transform → MotionEngine pipeline
    // ==================================================================

    #[test]
    fn compute_all_presets_produce_valid_transform() {
        let presets = [
            "ken-burns-slow-in",
            "ken-burns-slow-out",
            "ken-burns-pan-right",
            "ken-burns-pan-left",
            "push-in",
            "push-out",
            "drift",
            "static",
        ];
        for name in &presets {
            let motion = make_camera_motion(name);
            for frame in [0, 180, 360, 540, 720] {
                let result = compute_frame_transform(&motion, frame, 720, 24);
                assert!(
                    result.is_ok(),
                    "preset {name} frame {frame} failed: {result:?}"
                );
            }
        }
    }

    #[test]
    fn compute_transform_serde_roundtrip() {
        let motion = make_camera_motion("ken-burns-slow-in");
        let t = compute_frame_transform(&motion, 360, 720, 24).unwrap();
        let json = serde_json::to_string(&t).unwrap();
        let parsed: Transform = serde_json::from_str(&json).unwrap();
        assert_eq!(t, parsed);
    }

    // ==================================================================
    // Easing override integration tests (M4.3)
    // ==================================================================

    #[test]
    fn compute_with_easing_override_linear() {
        let motion = CameraMotion {
            motion_type: "custom".to_owned(),
            easing: Some("linear".to_owned()),
            keyframes: Some(vec![
                make_keyframe(0.0, 0.0, 0.0, 1.0, 0.0),
                make_keyframe(30.0, 1.0, 1.0, 2.0, 90.0),
            ]),
        };
        // frame 360, 720 total, 24fps → t=15.0s in 30s animation → normalized 0.5
        // Linear: translate_x = 0.5 * 1.0 = 0.5
        let t = compute_frame_transform(&motion, 360, 720, 24).unwrap();
        assert!(
            (t.translate_x - 0.5).abs() < 1e-6,
            "linear translate_x should be 0.5: {}",
            t.translate_x
        );
    }

    #[test]
    fn compute_with_easing_override_ease_in() {
        let motion = CameraMotion {
            motion_type: "custom".to_owned(),
            easing: Some("ease-in".to_owned()),
            keyframes: Some(vec![
                make_keyframe(0.0, 0.0, 0.0, 1.0, 0.0),
                make_keyframe(30.0, 1.0, 1.0, 2.0, 90.0),
            ]),
        };
        // frame 180, 720 total, 24fps → t=7.5s → normalized 0.25
        // ease-in: 0.25² = 0.0625 → translate_x = 0.0625
        let t = compute_frame_transform(&motion, 180, 720, 24).unwrap();
        assert!(
            t.translate_x < 0.15,
            "ease-in translate_x should be less than linear (0.25): {}",
            t.translate_x
        );
        assert!(
            t.translate_x > 0.0,
            "ease-in translate_x should be > 0: {}",
            t.translate_x
        );
    }

    #[test]
    fn compute_with_easing_override_ease_out() {
        let motion = CameraMotion {
            motion_type: "custom".to_owned(),
            easing: Some("ease-out".to_owned()),
            keyframes: Some(vec![
                make_keyframe(0.0, 0.0, 0.0, 1.0, 0.0),
                make_keyframe(30.0, 1.0, 1.0, 2.0, 90.0),
            ]),
        };
        // frame 180, 720 total, 24fps → t=7.5s → normalized 0.25
        // ease-out: 1-(1-0.25)² = 1-0.5625 = 0.4375 → translate_x = 0.4375
        let t = compute_frame_transform(&motion, 180, 720, 24).unwrap();
        assert!(
            t.translate_x > 0.35,
            "ease-out translate_x should be more than linear (0.25): {}",
            t.translate_x
        );
    }

    #[test]
    fn compute_with_easing_override_ease_in_out() {
        let motion = CameraMotion {
            motion_type: "custom".to_owned(),
            easing: Some("ease-in-out".to_owned()),
            keyframes: Some(vec![
                make_keyframe(0.0, 0.0, 0.0, 1.0, 0.0),
                make_keyframe(30.0, 1.0, 1.0, 2.0, 90.0),
            ]),
        };
        // frame 360, 720 total, 24fps → t=15.0s → normalized 0.5
        // ease-in-out at 0.5 ≈ 0.5 → translate_x = 0.5
        let t = compute_frame_transform(&motion, 360, 720, 24).unwrap();
        assert!(
            (t.translate_x - 0.5).abs() < 0.05,
            "ease-in-out translate_x should be ~0.5: {}",
            t.translate_x
        );
    }

    #[test]
    fn compute_with_easing_override_hold() {
        let motion = CameraMotion {
            motion_type: "custom".to_owned(),
            easing: Some("hold".to_owned()),
            keyframes: Some(vec![
                make_keyframe(0.0, 0.0, 0.0, 1.0, 0.0),
                make_keyframe(30.0, 1.0, 1.0, 2.0, 90.0),
            ]),
        };
        // At quarter time, hold should keep initial values
        let t = compute_frame_transform(&motion, 180, 720, 24).unwrap();
        assert!(
            t.translate_x.abs() < f64::EPSILON,
            "hold translate_x should be 0 at quarter time: {}",
            t.translate_x
        );
        assert!(
            t.translate_y.abs() < f64::EPSILON,
            "hold translate_y should be 0 at quarter time: {}",
            t.translate_y
        );
        assert!(
            (t.scale_x - 1.0).abs() < f64::EPSILON,
            "hold scale_x should be 1.0 at quarter time: {}",
            t.scale_x
        );
        assert!(
            t.rotation.abs() < f64::EPSILON,
            "hold rotation should be 0 at quarter time: {}",
            t.rotation
        );
    }

    #[test]
    fn compute_hold_at_99_percent_still_initial() {
        let motion = CameraMotion {
            motion_type: "custom".to_owned(),
            easing: Some("hold".to_owned()),
            keyframes: Some(vec![
                make_keyframe(0.0, 0.0, 0.0, 1.0, 0.0),
                make_keyframe(30.0, 1.0, 1.0, 2.0, 90.0),
            ]),
        };
        // At 99% of 30s (29.7s) → frame ~713 → still holding at initial values
        let t = compute_frame_transform(&motion, 713, 720, 24).unwrap();
        assert!(
            t.translate_x.abs() < f64::EPSILON,
            "hold translate_x should be 0 near end: {}",
            t.translate_x
        );
        assert!(
            (t.scale_x - 1.0).abs() < f64::EPSILON,
            "hold scale_x should be 1.0 near end: {}",
            t.scale_x
        );
    }

    #[test]
    fn compute_without_easing_uses_linear_default() {
        let motion_with_none = CameraMotion {
            motion_type: "custom".to_owned(),
            easing: None,
            keyframes: Some(vec![
                make_keyframe(0.0, 0.0, 0.0, 1.0, 0.0),
                make_keyframe(30.0, 1.0, 1.0, 2.0, 90.0),
            ]),
        };
        let motion_with_linear = CameraMotion {
            motion_type: "custom".to_owned(),
            easing: Some("linear".to_owned()),
            keyframes: Some(vec![
                make_keyframe(0.0, 0.0, 0.0, 1.0, 0.0),
                make_keyframe(30.0, 1.0, 1.0, 2.0, 90.0),
            ]),
        };
        let t_none = compute_frame_transform(&motion_with_none, 360, 720, 24).unwrap();
        let t_linear = compute_frame_transform(&motion_with_linear, 360, 720, 24).unwrap();
        assert_eq!(t_none, t_linear, "None easing should behave like linear");
    }

    #[test]
    fn compute_unknown_easing_returns_error() {
        let motion = CameraMotion {
            motion_type: "custom".to_owned(),
            easing: Some("nonexistent-easing".to_owned()),
            keyframes: Some(vec![
                make_keyframe(0.0, 0.0, 0.0, 1.0, 0.0),
                make_keyframe(30.0, 1.0, 1.0, 2.0, 90.0),
            ]),
        };
        let result = compute_frame_transform(&motion, 360, 720, 24);
        assert!(result.is_err(), "unknown easing should return error");
        match result.unwrap_err() {
            MotionError::UnsupportedEasing { .. } => {} // expected
            other => panic!("expected UnsupportedEasing, got {other:?}"),
        }
    }

    #[test]
    fn compute_easing_does_not_affect_first_frame() {
        let easing_types = ["linear", "ease-in", "ease-out", "ease-in-out", "hold"];
        for easing in &easing_types {
            let motion = CameraMotion {
                motion_type: "custom".to_owned(),
                easing: Some(easing.to_string()),
                keyframes: Some(vec![
                    make_keyframe(0.0, 0.0, 0.0, 1.0, 0.0),
                    make_keyframe(30.0, 1.0, 1.0, 2.0, 90.0),
                ]),
            };
            let t = compute_frame_transform(&motion, 0, 720, 24).unwrap();
            assert_eq!(
                t,
                Transform::default(),
                "easing {easing}: first frame should be identity"
            );
        }
    }

    #[test]
    fn compute_easing_end_frame_reaches_target() {
        let easing_types = ["linear", "ease-in", "ease-out", "ease-in-out"];
        for easing in &easing_types {
            let motion = CameraMotion {
                motion_type: "custom".to_owned(),
                easing: Some(easing.to_string()),
                keyframes: Some(vec![
                    make_keyframe(0.0, 0.0, 0.0, 1.0, 0.0),
                    make_keyframe(30.0, 1.0, 1.0, 2.0, 90.0),
                ]),
            };
            let t = compute_frame_transform(&motion, 720, 720, 24).unwrap();
            // At end (t=30.0s), all non-hold easings reach the target values
            assert!(
                (t.translate_x - 1.0).abs() < 1e-6,
                "easing {easing}: end frame translate_x should be 1.0, got {}",
                t.translate_x
            );
            assert!(
                (t.scale_x - 2.0).abs() < 1e-6,
                "easing {easing}: end frame scale_x should be 2.0, got {}",
                t.scale_x
            );
            assert!(
                (t.rotation - 90.0).abs() < 1e-6,
                "easing {easing}: end frame rotation should be 90.0, got {}",
                t.rotation
            );
        }
    }

    #[test]
    fn compute_easing_deterministic_across_frames() {
        let motion = CameraMotion {
            motion_type: "custom".to_owned(),
            easing: Some("ease-in-out".to_owned()),
            keyframes: Some(vec![
                make_keyframe(0.0, 0.0, 0.0, 1.0, 0.0),
                make_keyframe(30.0, 1.0, 1.0, 2.0, 90.0),
            ]),
        };
        // Run each frame 10 times and verify determinism
        for frame in [0, 180, 360, 540, 720] {
            let reference = compute_frame_transform(&motion, frame, 720, 24).unwrap();
            for i in 0..10 {
                let t = compute_frame_transform(&motion, frame, 720, 24).unwrap();
                assert_eq!(
                    reference, t,
                    "easing deterministic: frame {frame} call {i} differs"
                );
            }
        }
    }

    #[test]
    fn compute_easing_all_types_with_all_presets() {
        // Verify that the easing override doesn't break any preset
        let presets = [
            "ken-burns-slow-in",
            "ken-burns-slow-out",
            "ken-burns-pan-right",
            "ken-burns-pan-left",
            "push-in",
            "push-out",
            "drift",
            "static",
        ];
        for name in &presets {
            let motion = make_camera_motion(name);
            for frame in [0, 180, 360, 540, 720] {
                let result = compute_frame_transform(&motion, frame, 720, 24);
                assert!(
                    result.is_ok(),
                    "preset {name} frame {frame} failed: {result:?}"
                );
            }
        }
    }

    #[test]
    fn compute_hold_rotation_and_zoom() {
        let motion = CameraMotion {
            motion_type: "custom".to_owned(),
            easing: Some("hold".to_owned()),
            keyframes: Some(vec![
                make_keyframe(0.0, 0.0, 0.0, 1.0, 0.0),
                make_keyframe(30.0, 1.0, 1.0, 2.0, 90.0),
            ]),
        };
        let t = compute_frame_transform(&motion, 360, 720, 24).unwrap();
        // Hold should preserve initial zoom and rotation
        assert!(
            (t.scale_x - 1.0).abs() < f64::EPSILON,
            "hold scale_x should be 1.0: {}",
            t.scale_x
        );
        assert!(
            (t.scale_y - 1.0).abs() < f64::EPSILON,
            "hold scale_y should be 1.0: {}",
            t.scale_y
        );
        assert!(
            t.rotation.abs() < f64::EPSILON,
            "hold rotation should be 0: {}",
            t.rotation
        );
    }

    // ==================================================================
    // Architecture tests
    // ==================================================================

    #[test]
    fn no_unsafe_in_compute_module() {
        let source = include_str!("compute.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "compute.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("compute.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.starts_with("///") {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "compute.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("compute.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.starts_with("///") {
                continue;
            }
            assert!(
                !trimmed.contains(".expect("),
                "compute.rs line {}: expect() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("compute.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "compute.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_todo_or_fixme_in_production_code() {
        let source = include_str!("compute.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("TODO"), "compute.rs contains TODO");
        assert!(!prod.contains("FIXME"), "compute.rs contains FIXME");
        assert!(!prod.contains("HACK"), "compute.rs contains HACK");
        assert!(!prod.contains("todo!"), "compute.rs contains todo!()");
        assert!(
            !prod.contains("unimplemented!"),
            "compute.rs contains unimplemented!()"
        );
    }

    #[test]
    fn no_forbidden_imports_in_production_code() {
        let source = include_str!("compute.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        let forbidden = ["rand::", "reqwest::", "tokio::", "async_std::"];
        for imp in &forbidden {
            assert!(
                !prod.contains(imp),
                "compute.rs contains forbidden import: {imp}"
            );
        }
    }
}
