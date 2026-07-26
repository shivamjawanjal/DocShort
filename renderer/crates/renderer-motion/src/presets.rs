//! AITL CameraMotion preset registry and resolution.
//!
//! [`PRESET_REGISTRY`] maps named AITL `motion_type` strings to
//! concrete animation curve definitions. [`resolve_motion()`] is
//! the public entry point that converts a [`CameraMotion`] into
//! a list of [`Animation`] objects ready for the interpolation engine.
//!
//! # Supported Presets
//!
//! | Preset | Property | Range | Description |
//! |---|---|---|---|
//! | `ken-burns-slow-in` | Scale | 1.0→1.15 | Slow zoom in |
//! | `ken-burns-slow-out` | Scale | 1.15→1.0 | Slow zoom out |
//! | `ken-burns-pan-right` | Position X | 0.0→0.1 | Pan right |
//! | `ken-burns-pan-left` | Position X | 0.0→-0.1 | Pan left |
//! | `push-in` | Scale | 1.0→1.3 | Faster zoom in |
//! | `push-out` | Scale | 1.3→1.0 | Faster zoom out |
//! | `drift` | Position X+Y | gentle | Slow diagonal drift |
//! | `static` | (none) | — | No motion |
//!
//! # Examples
//!
//! ```ignore
//! use renderer_motion::presets::resolve_motion;
//! use renderer_core::project::CameraMotion;
//!
//! let motion = CameraMotion {
//!     motion_type: "ken-burns-slow-in".into(),
//!     easing: None,
//!     keyframes: None,
//! };
//! let animations = resolve_motion(&motion, 720, 24)?;
//! assert_eq!(animations.len(), 1);
//! ```

use once_cell::sync::Lazy;

use crate::animation::{Animation, AnimationType};
use crate::error::MotionError;
use crate::keyframe::{Keyframe, KeyframeProperty};

/// Internal definition for constructing an Animation from a preset.
///
/// Each preset entry defines:
/// - `make_property`: function that wraps a scalar value into a `KeyframeProperty`
/// - `keyframes`: list of `(time_normalized, scalar_value)` pairs in `[0.0, 1.0]`
/// - `animation_type`: the interpolation type (Linear, EaseIn, EaseOut, EaseInOut)
struct PresetDef {
    make_property: fn(f64) -> KeyframeProperty,
    keyframes: Vec<(f64, f64)>,
    animation_type: AnimationType,
}

/// Pre-defined animation curves for AITL named presets.
///
/// The registry is initialized once (via `once_cell::sync::Lazy`) and
/// is immutable thereafter. All lookups are O(1) via `HashMap`.
///
/// # Determinism
///
/// The registry is only used for key-based lookup, never for iteration
/// order. This avoids any non-determinism from `HashMap` iteration.
static PRESET_REGISTRY: Lazy<std::collections::HashMap<&'static str, Vec<PresetDef>>> =
    Lazy::new(|| {
        let mut m = std::collections::HashMap::new();

        // ken-burns-slow-in: scale 1.0 → 1.15 over full duration
        m.insert(
            "ken-burns-slow-in",
            vec![PresetDef {
                make_property: |v| KeyframeProperty::Scale {
                    scale_x: v,
                    scale_y: v,
                },
                keyframes: vec![(0.0, 1.0), (1.0, 1.15)],
                animation_type: AnimationType::EaseInOut,
            }],
        );

        // ken-burns-slow-out: scale 1.15 → 1.0
        m.insert(
            "ken-burns-slow-out",
            vec![PresetDef {
                make_property: |v| KeyframeProperty::Scale {
                    scale_x: v,
                    scale_y: v,
                },
                keyframes: vec![(0.0, 1.15), (1.0, 1.0)],
                animation_type: AnimationType::EaseInOut,
            }],
        );

        // ken-burns-pan-right: translate_x 0.0 → 0.1
        m.insert(
            "ken-burns-pan-right",
            vec![PresetDef {
                make_property: |v| KeyframeProperty::Position { x: v, y: 0.0 },
                keyframes: vec![(0.0, 0.0), (1.0, 0.1)],
                animation_type: AnimationType::EaseInOut,
            }],
        );

        // ken-burns-pan-left: translate_x 0.0 → -0.1
        m.insert(
            "ken-burns-pan-left",
            vec![PresetDef {
                make_property: |v| KeyframeProperty::Position { x: v, y: 0.0 },
                keyframes: vec![(0.0, 0.0), (1.0, -0.1)],
                animation_type: AnimationType::EaseInOut,
            }],
        );

        // push-in: scale 1.0 → 1.3
        m.insert(
            "push-in",
            vec![PresetDef {
                make_property: |v| KeyframeProperty::Scale {
                    scale_x: v,
                    scale_y: v,
                },
                keyframes: vec![(0.0, 1.0), (1.0, 1.3)],
                animation_type: AnimationType::EaseIn,
            }],
        );

        // push-out: scale 1.3 → 1.0
        m.insert(
            "push-out",
            vec![PresetDef {
                make_property: |v| KeyframeProperty::Scale {
                    scale_x: v,
                    scale_y: v,
                },
                keyframes: vec![(0.0, 1.3), (1.0, 1.0)],
                animation_type: AnimationType::EaseOut,
            }],
        );

        // drift: translate_x 0.0 → 0.05 AND translate_y 0.0 → 0.03
        // Combined into a single Position animation to avoid duplicate
        // property types (which MotionEngine::validate_animation_set rejects).
        m.insert(
            "drift",
            vec![PresetDef {
                make_property: |v| KeyframeProperty::Position {
                    x: v,
                    y: v * (0.03 / 0.05),
                },
                keyframes: vec![(0.0, 0.0), (1.0, 0.05)],
                animation_type: AnimationType::EaseInOut,
            }],
        );

        // static: empty — no motion
        m.insert("static", vec![]);

        m
    });

/// Maximum zoom factor across all presets.
pub const MAX_PRESET_ZOOM: f64 = 1.3;

/// Returns `true` if the given name is a known preset in the registry.
pub fn is_known_preset(name: &str) -> bool {
    PRESET_REGISTRY.contains_key(name)
}

/// Returns a sorted list of all known preset names.
///
/// This function is only available in test builds to verify the
/// registry contents. Production code should only use `is_known_preset()`.
#[cfg(test)]
pub fn known_preset_names() -> Vec<&'static str> {
    let mut names: Vec<&'static str> = PRESET_REGISTRY.keys().copied().collect();
    names.sort();
    names
}

/// Resolve an AITL [`CameraMotion`] into a list of [`Animation`] objects.
///
/// This is the primary entry point for M4.1. It handles two cases:
///
/// 1. **Named preset**: Looks up `motion_type` in the `PRESET_REGISTRY`
///    and constructs `Animation` objects from the preset definition.
///    Keyframe times are scaled from normalized `[0.0, 1.0]` to seconds
///    based on `total_frames` and `fps`.
///
/// 2. **Keyframe-based** (CameraMotion.1): If `motion.keyframes` is
///    `Some`, those keyframes are converted directly into `Animation`
///    objects, bypassing the preset registry.
///
/// 3. **Static**: If `motion_type` is `"static"` or no keyframes are
///    provided, returns an empty `Vec` (no motion).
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
/// Returns `MotionError::UnknownPreset` if the `motion_type` is not in
/// the registry and no keyframes are provided. Returns
/// `MotionError::UnsupportedEasing` if the easing string is not recognized.
pub fn resolve_motion(
    motion: &renderer_core::project::CameraMotion,
    total_frames: u64,
    fps: u32,
) -> Result<Vec<Animation>, MotionError> {
    // Case 1: explicit keyframes (CameraMotion.1)
    if let Some(ref keyframes) = motion.keyframes {
        if keyframes.is_empty() {
            return Ok(vec![]);
        }
        // Resolve easing override for keyframe motions
        let easing_override = resolve_easing_override(&motion.easing)?;
        return resolve_keyframe_motion(keyframes, easing_override);
    }

    // Case 2: named preset lookup
    let preset_name = motion.motion_type.trim();
    if preset_name.is_empty() || preset_name == "static" {
        return Ok(vec![]);
    }

    let defs = match PRESET_REGISTRY.get(preset_name) {
        Some(d) => d,
        None => {
            return Err(MotionError::UnknownPreset(preset_name.to_owned()));
        }
    };

    if defs.is_empty() {
        return Ok(vec![]);
    }

    // Compute total duration in seconds
    let duration_secs = if fps > 0 && total_frames > 0 {
        (total_frames as f64) / (fps as f64)
    } else {
        1.0 // fallback: normalized time maps to 1 second
    };

    // Resolve easing override from CameraMotion.easing
    let easing_override = resolve_easing_override(&motion.easing)?;

    let mut animations = Vec::with_capacity(defs.len());
    for def in defs {
        let anim_type = easing_override.unwrap_or(def.animation_type);
        let anim = build_preset_animation(def, anim_type, duration_secs);
        animations.push(anim);
    }

    Ok(animations)
}

/// Resolve a list of CameraKeyframes into Animation objects.
///
/// Each CameraKeyframe has position, zoom, and rotation. We create
/// separate Animation objects for each property that changes.
///
/// Keyframe times are used in raw seconds (from `RationalTime.value / rate`),
/// matching the time domain of preset animations and the evaluator
/// (`MotionEngine::evaluate`).
///
/// If `easing_override` is `Some`, all animations use that easing type.
/// Otherwise, animations default to `AnimationType::Linear`.
fn resolve_keyframe_motion(
    keyframes: &[renderer_core::project::CameraKeyframe],
    easing_override: Option<crate::animation::AnimationType>,
) -> Result<Vec<Animation>, MotionError> {
    if keyframes.len() < 2 {
        return Err(MotionError::InvalidKeyframe {
            message: format!(
                "CameraMotion keyframes require at least 2 keyframes, got {}",
                keyframes.len()
            ),
        });
    }

    // Validate keyframe ordering (time must be ascending)
    for i in 1..keyframes.len() {
        let prev_secs = keyframes[i - 1].time.value / keyframes[i - 1].time.rate;
        let curr_secs = keyframes[i].time.value / keyframes[i].time.rate;
        if curr_secs < prev_secs - f64::EPSILON {
            return Err(MotionError::BrokenAnimationRange {
                message: format!(
                    "CameraKeyframe at index {} has time {} < previous time {}",
                    i, curr_secs, prev_secs
                ),
            });
        }
    }

    // Extract per-property animations from the keyframe list
    let mut position_anims = Vec::new();
    let mut zoom_anims = Vec::new();
    let mut rotation_anims = Vec::new();

    for kf in keyframes {
        // Keyframe time in seconds — kept in raw seconds (not normalized)
        // to match the preset animation time domain. The evaluator
        // (MotionEngine::evaluate) expects times in seconds.
        let kf_secs = kf.time.value / kf.time.rate;

        position_anims.push(Keyframe::new(
            kf_secs,
            KeyframeProperty::Position {
                x: kf.position[0],
                y: kf.position[1],
            },
        ));
        zoom_anims.push(Keyframe::new(
            kf_secs,
            KeyframeProperty::Scale {
                scale_x: kf.zoom,
                scale_y: kf.zoom,
            },
        ));
        rotation_anims.push(Keyframe::new(
            kf_secs,
            KeyframeProperty::Rotation(kf.rotation),
        ));
    }

    let mut animations = Vec::new();
    let anim_type = easing_override.unwrap_or(AnimationType::Linear);

    if !position_anims.is_empty() {
        animations.push(Animation::new(anim_type, position_anims));
    }
    if !zoom_anims.is_empty() {
        animations.push(Animation::new(anim_type, zoom_anims));
    }
    if !rotation_anims.is_empty() {
        animations.push(Animation::new(anim_type, rotation_anims));
    }

    Ok(animations)
}

/// Build an Animation from a PresetDef, scaling normalized time to seconds.
fn build_preset_animation(
    def: &PresetDef,
    animation_type: AnimationType,
    duration_secs: f64,
) -> Animation {
    let keyframes: Vec<Keyframe> = def
        .keyframes
        .iter()
        .map(|&(normalized_time, value)| {
            let time_secs = normalized_time * duration_secs;
            Keyframe::new(time_secs, (def.make_property)(value))
        })
        .collect();

    Animation::new(animation_type, keyframes)
}

/// Parse an optional easing override string into an AnimationType.
///
/// Returns `Ok(None)` if the override is `None` or empty.
/// Returns `Ok(Some(AnimationType))` if the override matches a known name.
/// Returns `Err(UnsupportedEasing)` if the override is non-empty but unknown.
fn resolve_easing_override(easing: &Option<String>) -> Result<Option<AnimationType>, MotionError> {
    match easing {
        None => Ok(None),
        Some(name) => {
            let trimmed = name.trim();
            if trimmed.is_empty() {
                return Ok(None);
            }
            AnimationType::from_name(trimmed).map(Some).ok_or_else(|| {
                MotionError::UnsupportedEasing {
                    message: format!("unknown easing function: {trimmed}"),
                }
            })
        }
    }
}

// ==========================================================================
// Tests
// ==========================================================================

#[cfg(test)]
mod tests {
    use super::*;
    use renderer_core::project::{CameraKeyframe, CameraMotion, RationalTime};

    // ------------------------------------------------------------------
    // Helper: create a CameraMotion for testing
    // ------------------------------------------------------------------

    fn make_camera_motion(motion_type: &str) -> CameraMotion {
        CameraMotion {
            motion_type: motion_type.to_owned(),
            easing: None,
            keyframes: None,
        }
    }

    fn make_camera_motion_with_easing(motion_type: &str, easing: &str) -> CameraMotion {
        CameraMotion {
            motion_type: motion_type.to_owned(),
            easing: Some(easing.to_owned()),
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
    // Registry tests
    // ==================================================================

    #[test]
    fn registry_contains_all_8_presets() {
        let names = known_preset_names();
        assert_eq!(names.len(), 8);
        assert!(names.contains(&"ken-burns-slow-in"));
        assert!(names.contains(&"ken-burns-slow-out"));
        assert!(names.contains(&"ken-burns-pan-right"));
        assert!(names.contains(&"ken-burns-pan-left"));
        assert!(names.contains(&"push-in"));
        assert!(names.contains(&"push-out"));
        assert!(names.contains(&"drift"));
        assert!(names.contains(&"static"));
    }

    #[test]
    fn known_preset_names_are_sorted() {
        let names = known_preset_names();
        let mut sorted = names.clone();
        sorted.sort();
        assert_eq!(names, sorted);
    }

    #[test]
    fn is_known_preset_returns_true_for_valid() {
        assert!(is_known_preset("ken-burns-slow-in"));
        assert!(is_known_preset("push-in"));
        assert!(is_known_preset("static"));
        assert!(is_known_preset("drift"));
    }

    #[test]
    fn is_known_preset_returns_false_for_invalid() {
        assert!(!is_known_preset("spring"));
        assert!(!is_known_preset("bounce"));
        assert!(!is_known_preset(""));
        assert!(!is_known_preset("Ken-Burns-Slow-In")); // case-sensitive
    }

    #[test]
    fn max_preset_zoom_is_1_3() {
        assert!((MAX_PRESET_ZOOM - 1.3).abs() < f64::EPSILON);
    }

    // ==================================================================
    // resolve_motion: named presets
    // ==================================================================

    #[test]
    fn resolve_ken_burns_slow_in() {
        let motion = make_camera_motion("ken-burns-slow-in");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        assert_eq!(anims.len(), 1);
        assert_eq!(anims[0].animation_type(), AnimationType::EaseInOut);
        assert_eq!(anims[0].keyframe_count(), 2);

        // First keyframe: time=0, scale=(1.0, 1.0)
        let kf0 = &anims[0].keyframes()[0];
        assert!((kf0.time).abs() < f64::EPSILON);
        match kf0.property {
            KeyframeProperty::Scale { scale_x, scale_y } => {
                assert!((scale_x - 1.0).abs() < f64::EPSILON);
                assert!((scale_y - 1.0).abs() < f64::EPSILON);
            }
            _ => panic!("expected Scale property"),
        }

        // Second keyframe: time=30.0s (720/24), scale=(1.15, 1.15)
        let kf1 = &anims[0].keyframes()[1];
        assert!((kf1.time - 30.0).abs() < 1e-10);
        match kf1.property {
            KeyframeProperty::Scale { scale_x, scale_y } => {
                assert!((scale_x - 1.15).abs() < 1e-10);
                assert!((scale_y - 1.15).abs() < 1e-10);
            }
            _ => panic!("expected Scale property"),
        }
    }

    #[test]
    fn resolve_ken_burns_slow_out() {
        let motion = make_camera_motion("ken-burns-slow-out");
        let anims = resolve_motion(&motion, 480, 24).unwrap();
        assert_eq!(anims.len(), 1);
        assert_eq!(anims[0].animation_type(), AnimationType::EaseInOut);

        let kf0 = &anims[0].keyframes()[0];
        match kf0.property {
            KeyframeProperty::Scale { scale_x, .. } => {
                assert!((scale_x - 1.15).abs() < 1e-10);
            }
            _ => panic!("expected Scale"),
        }
        let kf1 = &anims[0].keyframes()[1];
        match kf1.property {
            KeyframeProperty::Scale { scale_x, .. } => {
                assert!((scale_x - 1.0).abs() < 1e-10);
            }
            _ => panic!("expected Scale"),
        }
    }

    #[test]
    fn resolve_ken_burns_pan_right() {
        let motion = make_camera_motion("ken-burns-pan-right");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        assert_eq!(anims.len(), 1);

        let kf = &anims[0].keyframes()[1];
        match kf.property {
            KeyframeProperty::Position { x, y } => {
                assert!((x - 0.1).abs() < 1e-10);
                assert!(y.abs() < 1e-10);
            }
            _ => panic!("expected Position"),
        }
    }

    #[test]
    fn resolve_ken_burns_pan_left() {
        let motion = make_camera_motion("ken-burns-pan-left");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        assert_eq!(anims.len(), 1);

        let kf = &anims[0].keyframes()[1];
        match kf.property {
            KeyframeProperty::Position { x, .. } => {
                assert!((x - (-0.1)).abs() < 1e-10);
            }
            _ => panic!("expected Position"),
        }
    }

    #[test]
    fn resolve_push_in() {
        let motion = make_camera_motion("push-in");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        assert_eq!(anims.len(), 1);
        assert_eq!(anims[0].animation_type(), AnimationType::EaseIn);

        let kf1 = &anims[0].keyframes()[1];
        match kf1.property {
            KeyframeProperty::Scale { scale_x, .. } => {
                assert!((scale_x - 1.3).abs() < 1e-10);
            }
            _ => panic!("expected Scale"),
        }
    }

    #[test]
    fn resolve_push_out() {
        let motion = make_camera_motion("push-out");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        assert_eq!(anims.len(), 1);
        assert_eq!(anims[0].animation_type(), AnimationType::EaseOut);

        let kf0 = &anims[0].keyframes()[0];
        match kf0.property {
            KeyframeProperty::Scale { scale_x, .. } => {
                assert!((scale_x - 1.3).abs() < 1e-10);
            }
            _ => panic!("expected Scale"),
        }
    }

    #[test]
    fn resolve_drift_produces_one_animation() {
        let motion = make_camera_motion("drift");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        assert_eq!(anims.len(), 1);
        assert_eq!(anims[0].animation_type(), AnimationType::EaseInOut);
        assert_eq!(anims[0].keyframe_count(), 2);

        // Verify both x and y are present in the Position keyframes
        let kf1 = &anims[0].keyframes()[1];
        match kf1.property {
            KeyframeProperty::Position { x, y } => {
                assert!((x - 0.05).abs() < 1e-10);
                assert!((y - 0.03).abs() < 1e-10);
            }
            _ => panic!("expected Position"),
        }
    }

    #[test]
    fn resolve_static_returns_empty() {
        let motion = make_camera_motion("static");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        assert!(anims.is_empty());
    }

    #[test]
    fn resolve_empty_motion_type_returns_empty() {
        let motion = make_camera_motion("");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        assert!(anims.is_empty());
    }

    #[test]
    fn resolve_whitespace_motion_type_returns_empty() {
        let motion = make_camera_motion("  ");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        assert!(anims.is_empty());
    }

    #[test]
    fn resolve_unknown_preset_returns_error() {
        let motion = make_camera_motion("spring-bounce");
        let result = resolve_motion(&motion, 720, 24);
        assert!(result.is_err());
        match result.unwrap_err() {
            MotionError::UnknownPreset(name) => {
                assert_eq!(name, "spring-bounce");
            }
            other => panic!("expected UnknownPreset, got {other:?}"),
        }
    }

    // ==================================================================
    // resolve_motion: easing override
    // ==================================================================

    #[test]
    fn resolve_with_easing_override_linear() {
        let motion = make_camera_motion_with_easing("ken-burns-slow-in", "linear");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        assert_eq!(anims.len(), 1);
        assert_eq!(anims[0].animation_type(), AnimationType::Linear);
    }

    #[test]
    fn resolve_with_easing_override_ease_in() {
        let motion = make_camera_motion_with_easing("ken-burns-slow-in", "ease-in");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        assert_eq!(anims[0].animation_type(), AnimationType::EaseIn);
    }

    #[test]
    fn resolve_with_easing_override_ease_out() {
        let motion = make_camera_motion_with_easing("ken-burns-slow-out", "ease-out");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        assert_eq!(anims[0].animation_type(), AnimationType::EaseOut);
    }

    #[test]
    fn resolve_with_easing_override_case_insensitive() {
        let motion = make_camera_motion_with_easing("push-in", "EASE_IN_OUT");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        assert_eq!(anims[0].animation_type(), AnimationType::EaseInOut);
    }

    #[test]
    fn resolve_with_easing_override_hyphenated() {
        let motion = make_camera_motion_with_easing("push-in", "ease-in-out");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        assert_eq!(anims[0].animation_type(), AnimationType::EaseInOut);
    }

    #[test]
    fn resolve_with_empty_easing_uses_preset_default() {
        let motion = make_camera_motion_with_easing("ken-burns-slow-in", "");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        assert_eq!(anims[0].animation_type(), AnimationType::EaseInOut);
    }

    #[test]
    fn resolve_with_unknown_easing_returns_error() {
        let motion = make_camera_motion_with_easing("push-in", "spring");
        let result = resolve_motion(&motion, 720, 24);
        assert!(result.is_err());
        match result.unwrap_err() {
            MotionError::UnsupportedEasing { .. } => {}
            other => panic!("expected UnsupportedEasing, got {other:?}"),
        }
    }

    // ==================================================================
    // resolve_motion: keyframe-based (CameraMotion.1)
    // ==================================================================

    #[test]
    fn resolve_keyframe_motion_basic() {
        let keyframes = vec![
            make_keyframe(0.0, 0.0, 0.0, 1.0, 0.0),
            make_keyframe(1.0, 0.1, 0.05, 1.2, 15.0),
        ];
        let motion = make_camera_motion_with_keyframes(keyframes);
        let anims = resolve_motion(&motion, 720, 24).unwrap();

        // Should produce 3 animations: position, zoom, rotation
        assert_eq!(anims.len(), 3);

        // Position animation
        match anims[0].keyframes()[0].property {
            KeyframeProperty::Position { x, y } => {
                assert!(x.abs() < 1e-10);
                assert!(y.abs() < 1e-10);
            }
            _ => panic!("expected Position"),
        }

        // Zoom animation
        match anims[1].keyframes()[1].property {
            KeyframeProperty::Scale { scale_x, scale_y } => {
                assert!((scale_x - 1.2).abs() < 1e-10);
                assert!((scale_y - 1.2).abs() < 1e-10);
            }
            _ => panic!("expected Scale"),
        }

        // Rotation animation
        match anims[2].keyframes()[1].property {
            KeyframeProperty::Rotation(r) => {
                assert!((r - 15.0).abs() < 1e-10);
            }
            _ => panic!("expected Rotation"),
        }
    }

    #[test]
    fn resolve_keyframe_motion_single_keyframe_returns_error() {
        let keyframes = vec![make_keyframe(0.0, 0.0, 0.0, 1.0, 0.0)];
        let motion = make_camera_motion_with_keyframes(keyframes);
        let result = resolve_motion(&motion, 720, 24);
        assert!(result.is_err());
        match result.unwrap_err() {
            MotionError::InvalidKeyframe { .. } => {}
            other => panic!("expected InvalidKeyframe, got {other:?}"),
        }
    }

    #[test]
    fn resolve_keyframe_motion_empty_keyframes_returns_empty() {
        let motion = CameraMotion {
            motion_type: "custom".to_owned(),
            easing: None,
            keyframes: Some(vec![]),
        };
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        assert!(anims.is_empty());
    }

    #[test]
    fn resolve_keyframe_motion_none_keyframes_uses_preset() {
        let motion = CameraMotion {
            motion_type: "push-in".to_owned(),
            easing: None,
            keyframes: None,
        };
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        assert_eq!(anims.len(), 1);
    }

    #[test]
    fn resolve_keyframe_motion_time_normalization() {
        // Keyframes at 0s and 1s, total_frames=480, fps=24 → duration=20s
        // Keyframe times are in raw seconds (not normalized), so the second
        // keyframe should be at time 1.0 seconds.
        let keyframes = vec![
            make_keyframe(0.0, 0.0, 0.0, 1.0, 0.0),
            make_keyframe(1.0, 0.1, 0.0, 1.0, 0.0),
        ];
        let motion = make_camera_motion_with_keyframes(keyframes);
        let anims = resolve_motion(&motion, 480, 24).unwrap();

        let kf1 = &anims[0].keyframes()[1];
        assert!((kf1.time - 1.0).abs() < 1e-10);
    }

    #[test]
    fn resolve_keyframe_motion_out_of_order_returns_error() {
        let keyframes = vec![
            make_keyframe(1.0, 0.0, 0.0, 1.0, 0.0),
            make_keyframe(0.0, 0.1, 0.0, 1.0, 0.0),
        ];
        let motion = make_camera_motion_with_keyframes(keyframes);
        let result = resolve_motion(&motion, 720, 24);
        assert!(result.is_err());
        match result.unwrap_err() {
            MotionError::BrokenAnimationRange { .. } => {}
            other => panic!("expected BrokenAnimationRange, got {other:?}"),
        }
    }

    // ==================================================================
    // resolve_motion: time scaling
    // ==================================================================

    #[test]
    fn resolve_preset_scales_time_by_fps_and_frames() {
        // 480 frames at 24fps = 20 seconds
        let motion = make_camera_motion("ken-burns-slow-in");
        let anims = resolve_motion(&motion, 480, 24).unwrap();
        let kf1 = &anims[0].keyframes()[1];
        assert!((kf1.time - 20.0).abs() < 1e-10);
    }

    #[test]
    fn resolve_preset_zero_frames_uses_fallback() {
        let motion = make_camera_motion("ken-burns-slow-in");
        let anims = resolve_motion(&motion, 0, 24).unwrap();
        let kf1 = &anims[0].keyframes()[1];
        // duration_secs = 1.0 (fallback), so time = 1.0
        assert!((kf1.time - 1.0).abs() < 1e-10);
    }

    #[test]
    fn resolve_preset_zero_fps_uses_fallback() {
        let motion = make_camera_motion("ken-burns-slow-in");
        let anims = resolve_motion(&motion, 720, 0).unwrap();
        let kf1 = &anims[0].keyframes()[1];
        // duration_secs = 1.0 (fallback)
        assert!((kf1.time - 1.0).abs() < 1e-10);
    }

    // ==================================================================
    // Determinism tests
    // ==================================================================

    #[test]
    fn resolve_motion_deterministic_same_input() {
        let motion = make_camera_motion("ken-burns-slow-in");
        let a1 = resolve_motion(&motion, 720, 24).unwrap();
        let a2 = resolve_motion(&motion, 720, 24).unwrap();
        assert_eq!(a1.len(), a2.len());
        for (anim1, anim2) in a1.iter().zip(a2.iter()) {
            assert_eq!(anim1.animation_type(), anim2.animation_type());
            assert_eq!(anim1.keyframe_count(), anim2.keyframe_count());
            for (kf1, kf2) in anim1.keyframes().iter().zip(anim2.keyframes()) {
                assert!((kf1.time - kf2.time).abs() < f64::EPSILON);
                assert_eq!(kf1.property, kf2.property);
            }
        }
    }

    #[test]
    fn resolve_motion_deterministic_100_calls() {
        let motion = make_camera_motion("push-in");
        for _ in 0..100 {
            let anims = resolve_motion(&motion, 720, 24).unwrap();
            assert_eq!(anims.len(), 1);
            assert_eq!(anims[0].keyframe_count(), 2);
        }
    }

    // ==================================================================
    // Serialization tests
    // ==================================================================

    #[test]
    fn resolved_animation_serde_roundtrip() {
        let motion = make_camera_motion("ken-burns-slow-in");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        let json = serde_json::to_string(&anims).unwrap();
        let parsed: Vec<Animation> = serde_json::from_str(&json).unwrap();
        assert_eq!(anims, parsed);
    }

    #[test]
    fn resolved_drift_animation_serde_roundtrip() {
        let motion = make_camera_motion("drift");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        let json = serde_json::to_string(&anims).unwrap();
        let parsed: Vec<Animation> = serde_json::from_str(&json).unwrap();
        assert_eq!(anims, parsed);
    }

    // ==================================================================
    // Edge cases
    // ==================================================================

    #[test]
    fn resolve_single_frame_segment() {
        let motion = make_camera_motion("ken-burns-slow-in");
        let anims = resolve_motion(&motion, 1, 24).unwrap();
        assert_eq!(anims.len(), 1);
        // duration = 1/24 seconds
        let expected_duration = 1.0 / 24.0;
        let kf1 = &anims[0].keyframes()[1];
        assert!((kf1.time - expected_duration).abs() < 1e-10);
    }

    #[test]
    fn resolve_large_segment() {
        let motion = make_camera_motion("push-in");
        // 120 seconds at 24fps = 2880 frames
        let anims = resolve_motion(&motion, 2880, 24).unwrap();
        let kf1 = &anims[0].keyframes()[1];
        assert!((kf1.time - 120.0).abs() < 1e-10);
    }

    #[test]
    fn resolve_all_presets_no_panic() {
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
            let result = resolve_motion(&motion, 720, 24);
            assert!(result.is_ok(), "preset {name} should resolve: {result:?}");
        }
    }

    #[test]
    fn resolve_all_presets_various_frame_counts() {
        let frame_counts = [1, 24, 100, 480, 720, 1440];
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
            for &frames in &frame_counts {
                let motion = make_camera_motion(name);
                let result = resolve_motion(&motion, frames, 24);
                assert!(
                    result.is_ok(),
                    "preset {name} with {frames} frames should resolve"
                );
            }
        }
    }

    #[test]
    fn resolve_keyframe_motion_preserves_position_values() {
        let keyframes = vec![
            make_keyframe(0.0, -0.2, 0.3, 1.0, 0.0),
            make_keyframe(2.0, 0.5, -0.1, 1.5, 45.0),
        ];
        let motion = make_camera_motion_with_keyframes(keyframes);
        let anims = resolve_motion(&motion, 720, 24).unwrap();

        // Position: start (-0.2, 0.3), end (0.5, -0.1)
        match anims[0].keyframes()[0].property {
            KeyframeProperty::Position { x, y } => {
                assert!((x - (-0.2)).abs() < 1e-10);
                assert!((y - 0.3).abs() < 1e-10);
            }
            _ => panic!("expected Position"),
        }
        match anims[0].keyframes()[1].property {
            KeyframeProperty::Position { x, y } => {
                assert!((x - 0.5).abs() < 1e-10);
                assert!((y - (-0.1)).abs() < 1e-10);
            }
            _ => panic!("expected Position"),
        }
    }

    #[test]
    fn resolve_preset_keyframe_times_are_sorted() {
        let motion = make_camera_motion("drift");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        for anim in &anims {
            let kfs = anim.keyframes();
            for i in 1..kfs.len() {
                assert!(
                    kfs[i].time >= kfs[i - 1].time,
                    "keyframes not sorted: {} < {}",
                    kfs[i].time,
                    kfs[i - 1].time
                );
            }
        }
    }

    #[test]
    fn resolve_preset_keyframe_times_in_seconds() {
        let motion = make_camera_motion("ken-burns-slow-in");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        // keyframe times should be in seconds, not normalized
        let kf0 = &anims[0].keyframes()[0];
        let kf1 = &anims[0].keyframes()[1];
        assert!((kf0.time).abs() < 1e-10); // 0.0 seconds
        assert!((kf1.time - 30.0).abs() < 1e-10); // 30.0 seconds (720/24)
    }

    // ==================================================================
    // Error propagation tests
    // ==================================================================

    #[test]
    fn resolve_unknown_preset_error_message_contains_name() {
        let motion = make_camera_motion("nonexistent");
        let err = resolve_motion(&motion, 720, 24).unwrap_err();
        let msg = err.to_string();
        assert!(msg.contains("nonexistent"));
    }

    #[test]
    fn resolve_single_keyframe_error_message_contains_count() {
        let keyframes = vec![make_keyframe(0.0, 0.0, 0.0, 1.0, 0.0)];
        let motion = make_camera_motion_with_keyframes(keyframes);
        let err = resolve_motion(&motion, 720, 24).unwrap_err();
        let msg = err.to_string();
        assert!(msg.contains("1")); // "got 1"
    }

    #[test]
    fn resolve_out_of_order_keyframes_error_message_contains_indices() {
        let keyframes = vec![
            make_keyframe(2.0, 0.0, 0.0, 1.0, 0.0),
            make_keyframe(1.0, 0.1, 0.0, 1.0, 0.0),
        ];
        let motion = make_camera_motion_with_keyframes(keyframes);
        let err = resolve_motion(&motion, 720, 24).unwrap_err();
        let msg = err.to_string();
        assert!(msg.contains("1")); // index 1
    }

    // ==================================================================
    // Architecture tests
    // ==================================================================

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
            if trimmed.starts_with("//") || trimmed.starts_with("///") {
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
    fn no_expect_in_production_code() {
        let source = include_str!("presets.rs");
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
                "presets.rs line {}: expect() in production code: {}",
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

    #[test]
    fn no_todo_or_fixme_in_production_code() {
        let source = include_str!("presets.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("TODO"), "presets.rs contains TODO");
        assert!(!prod.contains("FIXME"), "presets.rs contains FIXME");
        assert!(!prod.contains("HACK"), "presets.rs contains HACK");
    }

    #[test]
    fn no_global_mutable_state_in_production_code() {
        let source = include_str!("presets.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        // Lazy is immutable after init — that's acceptable
        assert!(
            !prod.contains("static mut"),
            "presets.rs must not contain static mut"
        );
    }

    #[test]
    fn registry_only_used_for_lookup_not_iteration() {
        // Verify that the production code only calls .get() on PRESET_REGISTRY,
        // never iterates. This is a design invariant for determinism.
        let source = include_str!("presets.rs");
        let prod_lines: Vec<&str> = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect();
        let prod = prod_lines.join("\n");

        // The only HashMap methods called in production should be .get() and .contains_key()
        // No .iter(), .keys(), .values(), .into_iter() etc.
        assert!(
            !prod.contains(".iter()"),
            "presets.rs must not iterate PRESET_REGISTRY in production code"
        );
        assert!(
            !prod.contains(".into_iter()"),
            "presets.rs must not consume PRESET_REGISTRY in production code"
        );
    }

    // ==================================================================
    // resolve_easing_override tests
    // ==================================================================

    #[test]
    fn easing_override_none_returns_none() {
        assert!(resolve_easing_override(&None).unwrap().is_none());
    }

    #[test]
    fn easing_override_empty_string_returns_none() {
        assert!(resolve_easing_override(&Some("".into())).unwrap().is_none());
    }

    #[test]
    fn easing_override_whitespace_returns_none() {
        assert!(resolve_easing_override(&Some("  ".into()))
            .unwrap()
            .is_none());
    }

    #[test]
    fn easing_override_valid_names() {
        let valid = ["linear", "ease-in", "ease-out", "ease-in-out"];
        for name in &valid {
            let result = resolve_easing_override(&Some(name.to_string()));
            assert!(result.is_ok(), "easing '{name}' should be valid");
            assert!(result.unwrap().is_some());
        }
    }

    #[test]
    fn easing_override_invalid_name_returns_error() {
        let result = resolve_easing_override(&Some("bounce".into()));
        assert!(result.is_err());
        match result.unwrap_err() {
            MotionError::UnsupportedEasing { message } => {
                assert!(message.contains("bounce"));
            }
            other => panic!("expected UnsupportedEasing, got {other:?}"),
        }
    }

    // ==================================================================
    // Integration: presets produce valid animations for MotionEngine
    // ==================================================================

    #[test]
    fn preset_produces_valid_animation_for_engine() {
        use crate::motion::MotionEngine;

        let presets = [
            "ken-burns-slow-in",
            "ken-burns-slow-out",
            "ken-burns-pan-right",
            "ken-burns-pan-left",
            "push-in",
            "push-out",
        ];
        for name in &presets {
            let motion = make_camera_motion(name);
            let anims = resolve_motion(&motion, 720, 24).unwrap();
            // Should be evaluable by MotionEngine at t=0.0 and t=1.0
            let t0 = MotionEngine::evaluate(&anims, 0.0);
            assert!(t0.is_ok(), "preset {name} should evaluate at t=0.0");
            let t1 = MotionEngine::evaluate(&anims, 15.0);
            assert!(t1.is_ok(), "preset {name} should evaluate at t=15.0");
        }
    }

    #[test]
    fn preset_drift_produces_valid_animation_for_engine() {
        use crate::motion::MotionEngine;

        let motion = make_camera_motion("drift");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        let result = MotionEngine::evaluate(&anims, 5.0);
        assert!(result.is_ok());
    }

    #[test]
    fn preset_static_evaluates_to_identity() {
        use crate::motion::MotionEngine;
        use crate::transform::Transform;

        let motion = make_camera_motion("static");
        let anims = resolve_motion(&motion, 720, 24).unwrap();
        assert!(anims.is_empty());

        // Empty animations should return identity transform
        let transform = MotionEngine::evaluate(&anims, 5.0).unwrap();
        assert_eq!(transform, Transform::default());
    }
}
