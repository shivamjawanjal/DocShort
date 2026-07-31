//! Caption animation types for fade and colour interpolation.
//!
//! This module provides deterministic animation evaluation for caption
//! rendering. Animations are defined by a start/end time and start/end
//! value, and are evaluated at any point in time using linear interpolation.
//!
//! # Determinism
//!
//! All animation evaluation is pure and deterministic. Given the same
//! inputs, the output is always identical regardless of platform or
//! Rust version.

/// A fade animation that interpolates opacity over time.
///
/// Opacity is linearly interpolated between `start_opacity` and
/// `end_opacity` over the time range `[start_time_secs, end_time_secs]`.
/// Outside this range, the clamped endpoint value is returned.
///
/// # Examples
///
/// ```rust
/// use renderer_subtitle::animation::FadeAnimation;
///
/// let fade = FadeAnimation {
///     start_time_secs: 0.0,
///     end_time_secs: 1.0,
///     start_opacity: 0.0,
///     end_opacity: 1.0,
/// };
/// ```
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct FadeAnimation {
    /// Start time in seconds.
    pub start_time_secs: f64,
    /// End time in seconds.
    pub end_time_secs: f64,
    /// Opacity at start (0.0 = fully transparent, 1.0 = fully opaque).
    pub start_opacity: f32,
    /// Opacity at end.
    pub end_opacity: f32,
}

/// A colour animation that interpolates RGBA colour over time.
///
/// Each channel is linearly interpolated independently between
/// `start_colour` and `end_colour` over the time range.
///
/// # Examples
///
/// ```rust
/// use renderer_subtitle::animation::ColourAnimation;
///
/// let anim = ColourAnimation {
///     start_time_secs: 0.0,
///     end_time_secs: 0.5,
///     start_colour: [255, 255, 255, 255],
///     end_colour: [255, 0, 0, 255],
/// };
/// ```
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct ColourAnimation {
    /// Start time in seconds.
    pub start_time_secs: f64,
    /// End time in seconds.
    pub end_time_secs: f64,
    /// RGBA colour at start.
    pub start_colour: [u8; 4],
    /// RGBA colour at end.
    pub end_colour: [u8; 4],
}

/// Computed animation state at a specific time.
///
/// Contains the evaluated opacity and colour tint resulting from
/// all active animations.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct AnimationState {
    /// Combined opacity (product of all fade animations).
    pub opacity: f32,
    /// Combined colour (product of all colour animations, 0-255 per channel).
    pub colour: [u8; 4],
}

impl Default for AnimationState {
    fn default() -> Self {
        Self {
            opacity: 1.0,
            colour: [255, 255, 255, 255],
        }
    }
}

/// Evaluates a fade animation at the given time.
///
/// Returns the interpolated opacity value. Outside the animation
/// time range, the clamped endpoint value is returned.
///
/// # Determinism
///
/// Pure function. Same inputs always produce the same output.
pub fn evaluate_fade(animation: &FadeAnimation, time_secs: f64) -> f32 {
    if time_secs <= animation.start_time_secs {
        return animation.start_opacity;
    }
    if time_secs >= animation.end_time_secs {
        return animation.end_opacity;
    }

    let duration = animation.end_time_secs - animation.start_time_secs;
    if duration <= 0.0 {
        return animation.end_opacity;
    }

    let t = ((time_secs - animation.start_time_secs) / duration) as f32;
    let t_clamped = t.clamp(0.0, 1.0);
    animation.start_opacity + (animation.end_opacity - animation.start_opacity) * t_clamped
}

/// Evaluates a colour animation at the given time.
///
/// Returns the interpolated RGBA colour. Each channel is independently
/// linearly interpolated. Outside the animation time range, the
/// clamped endpoint value is returned.
///
/// # Determinism
///
/// Pure function. Same inputs always produce the same output.
pub fn evaluate_colour(animation: &ColourAnimation, time_secs: f64) -> [u8; 4] {
    if time_secs <= animation.start_time_secs {
        return animation.start_colour;
    }
    if time_secs >= animation.end_time_secs {
        return animation.end_colour;
    }

    let duration = animation.end_time_secs - animation.start_time_secs;
    if duration <= 0.0 {
        return animation.end_colour;
    }

    let t = ((time_secs - animation.start_time_secs) / duration) as f32;
    let t_clamped = t.clamp(0.0, 1.0);

    let mut result = [0u8; 4];
    for (i, item) in result.iter_mut().enumerate() {
        let start = animation.start_colour[i] as f32;
        let end = animation.end_colour[i] as f32;
        *item = (start + (end - start) * t_clamped)
            .round()
            .clamp(0.0, 255.0) as u8;
    }
    result
}

/// Evaluates combined fade and colour animations at the given time.
///
/// Returns the combined [`AnimationState`] with opacity and colour.
/// If no animations are provided, returns the default state
/// (opacity 1.0, white).
///
/// # Determinism
///
/// Pure function. Same inputs always produce the same output.
pub fn evaluate_animations(
    fade: Option<&FadeAnimation>,
    colour_anim: Option<&ColourAnimation>,
    time_secs: f64,
) -> AnimationState {
    let opacity = fade.map(|f| evaluate_fade(f, time_secs)).unwrap_or(1.0);
    let colour = colour_anim
        .map(|c| evaluate_colour(c, time_secs))
        .unwrap_or([255, 255, 255, 255]);

    AnimationState { opacity, colour }
}

/// Applies an animation state to a base colour.
///
/// Multiplies the base colour channels by the animation tint and
/// applies the combined opacity to the alpha channel.
pub fn apply_animation_to_colour(base_colour: [u8; 4], state: &AnimationState) -> [u8; 4] {
    let r = (base_colour[0] as f32 * state.colour[0] as f32 / 255.0).clamp(0.0, 255.0) as u8;
    let g = (base_colour[1] as f32 * state.colour[1] as f32 / 255.0).clamp(0.0, 255.0) as u8;
    let b = (base_colour[2] as f32 * state.colour[2] as f32 / 255.0).clamp(0.0, 255.0) as u8;
    let a = (base_colour[3] as f32 * state.opacity).clamp(0.0, 255.0) as u8;
    [r, g, b, a]
}

#[cfg(test)]
mod tests {
    use super::*;

    // ------------------------------------------------------------------
    // FadeAnimation tests
    // ------------------------------------------------------------------

    #[test]
    fn fade_before_start_returns_start_opacity() {
        let anim = FadeAnimation {
            start_time_secs: 1.0,
            end_time_secs: 2.0,
            start_opacity: 0.0,
            end_opacity: 1.0,
        };
        assert!((evaluate_fade(&anim, 0.0) - 0.0).abs() < f32::EPSILON);
    }

    #[test]
    fn fade_at_start_returns_start_opacity() {
        let anim = FadeAnimation {
            start_time_secs: 1.0,
            end_time_secs: 2.0,
            start_opacity: 0.0,
            end_opacity: 1.0,
        };
        assert!((evaluate_fade(&anim, 1.0) - 0.0).abs() < f32::EPSILON);
    }

    #[test]
    fn fade_at_end_returns_end_opacity() {
        let anim = FadeAnimation {
            start_time_secs: 1.0,
            end_time_secs: 2.0,
            start_opacity: 0.0,
            end_opacity: 1.0,
        };
        assert!((evaluate_fade(&anim, 2.0) - 1.0).abs() < f32::EPSILON);
    }

    #[test]
    fn fade_after_end_returns_end_opacity() {
        let anim = FadeAnimation {
            start_time_secs: 1.0,
            end_time_secs: 2.0,
            start_opacity: 0.0,
            end_opacity: 1.0,
        };
        assert!((evaluate_fade(&anim, 5.0) - 1.0).abs() < f32::EPSILON);
    }

    #[test]
    fn fade_midpoint() {
        let anim = FadeAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_opacity: 0.0,
            end_opacity: 1.0,
        };
        assert!((evaluate_fade(&anim, 0.5) - 0.5).abs() < f32::EPSILON);
    }

    #[test]
    fn fade_quarter_point() {
        let anim = FadeAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_opacity: 0.0,
            end_opacity: 1.0,
        };
        assert!((evaluate_fade(&anim, 0.25) - 0.25).abs() < f32::EPSILON);
    }

    #[test]
    fn fade_reverse() {
        let anim = FadeAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_opacity: 1.0,
            end_opacity: 0.0,
        };
        assert!((evaluate_fade(&anim, 0.5) - 0.5).abs() < f32::EPSILON);
    }

    #[test]
    fn fade_same_start_and_end() {
        let anim = FadeAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_opacity: 0.5,
            end_opacity: 0.5,
        };
        assert!((evaluate_fade(&anim, 0.5) - 0.5).abs() < f32::EPSILON);
    }

    #[test]
    fn fade_zero_duration() {
        let anim = FadeAnimation {
            start_time_secs: 1.0,
            end_time_secs: 1.0,
            start_opacity: 0.0,
            end_opacity: 1.0,
        };
        // When start == end, time == start returns start (boundary priority)
        assert!((evaluate_fade(&anim, 1.0) - 0.0).abs() < f32::EPSILON);
    }

    #[test]
    fn fade_negative_duration() {
        let anim = FadeAnimation {
            start_time_secs: 2.0,
            end_time_secs: 1.0,
            start_opacity: 0.0,
            end_opacity: 1.0,
        };
        // time < start, returns start
        assert!((evaluate_fade(&anim, 0.0) - 0.0).abs() < f32::EPSILON);
        // time > end, returns end
        assert!((evaluate_fade(&anim, 3.0) - 1.0).abs() < f32::EPSILON);
    }

    #[test]
    fn fade_deterministic() {
        let anim = FadeAnimation {
            start_time_secs: 0.5,
            end_time_secs: 2.5,
            start_opacity: 0.2,
            end_opacity: 0.9,
        };
        let a = evaluate_fade(&anim, 1.5);
        let b = evaluate_fade(&anim, 1.5);
        assert!((a - b).abs() < f32::EPSILON);
    }

    // ------------------------------------------------------------------
    // ColourAnimation tests
    // ------------------------------------------------------------------

    #[test]
    fn colour_before_start() {
        let anim = ColourAnimation {
            start_time_secs: 1.0,
            end_time_secs: 2.0,
            start_colour: [255, 0, 0, 255],
            end_colour: [0, 0, 255, 255],
        };
        assert_eq!(evaluate_colour(&anim, 0.0), [255, 0, 0, 255]);
    }

    #[test]
    fn colour_at_end() {
        let anim = ColourAnimation {
            start_time_secs: 1.0,
            end_time_secs: 2.0,
            start_colour: [255, 0, 0, 255],
            end_colour: [0, 0, 255, 255],
        };
        assert_eq!(evaluate_colour(&anim, 2.0), [0, 0, 255, 255]);
    }

    #[test]
    fn colour_after_end() {
        let anim = ColourAnimation {
            start_time_secs: 1.0,
            end_time_secs: 2.0,
            start_colour: [255, 0, 0, 255],
            end_colour: [0, 0, 255, 255],
        };
        assert_eq!(evaluate_colour(&anim, 5.0), [0, 0, 255, 255]);
    }

    #[test]
    fn colour_midpoint() {
        let anim = ColourAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_colour: [0, 0, 0, 255],
            end_colour: [255, 255, 255, 255],
        };
        let mid = evaluate_colour(&anim, 0.5);
        // Each channel should be ~127 or ~128
        assert!((mid[0] as i32 - 127).unsigned_abs() <= 1);
        assert!((mid[1] as i32 - 127).unsigned_abs() <= 1);
        assert!((mid[2] as i32 - 127).unsigned_abs() <= 1);
        assert_eq!(mid[3], 255);
    }

    #[test]
    fn colour_same_start_and_end() {
        let anim = ColourAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_colour: [100, 150, 200, 255],
            end_colour: [100, 150, 200, 255],
        };
        assert_eq!(evaluate_colour(&anim, 0.5), [100, 150, 200, 255]);
    }

    #[test]
    fn colour_zero_duration() {
        let anim = ColourAnimation {
            start_time_secs: 1.0,
            end_time_secs: 1.0,
            start_colour: [255, 0, 0, 255],
            end_colour: [0, 255, 0, 255],
        };
        // When start == end, time == start returns start (boundary priority)
        assert_eq!(evaluate_colour(&anim, 1.0), [255, 0, 0, 255]);
    }

    #[test]
    fn colour_alpha_channel() {
        let anim = ColourAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_colour: [255, 255, 255, 0],
            end_colour: [255, 255, 255, 255],
        };
        let mid = evaluate_colour(&anim, 0.5);
        assert!((mid[3] as i32 - 127).unsigned_abs() <= 1);
    }

    #[test]
    fn colour_deterministic() {
        let anim = ColourAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_colour: [10, 20, 30, 40],
            end_colour: [200, 210, 220, 230],
        };
        let a = evaluate_colour(&anim, 0.3);
        let b = evaluate_colour(&anim, 0.3);
        assert_eq!(a, b);
    }

    #[test]
    fn colour_clamping() {
        let anim = ColourAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_colour: [0, 0, 0, 0],
            end_colour: [255, 255, 255, 255],
        };
        // Ensure all values are valid u8 (0-255 is implicit for u8)
        let result = evaluate_colour(&anim, 0.5);
        // Verify each channel was properly interpolated (not just u8 bounds)
        assert!(result[0] > 0, "red channel should be interpolated");
        assert!(result[3] > 0, "alpha channel should be interpolated");
    }

    // ------------------------------------------------------------------
    // evaluate_animations tests
    // ------------------------------------------------------------------

    #[test]
    fn evaluate_animations_no_animations() {
        let state = evaluate_animations(None, None, 0.5);
        assert!((state.opacity - 1.0).abs() < f32::EPSILON);
        assert_eq!(state.colour, [255, 255, 255, 255]);
    }

    #[test]
    fn evaluate_animations_fade_only() {
        let fade = FadeAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_opacity: 0.0,
            end_opacity: 1.0,
        };
        let state = evaluate_animations(Some(&fade), None, 0.5);
        assert!((state.opacity - 0.5).abs() < f32::EPSILON);
        assert_eq!(state.colour, [255, 255, 255, 255]);
    }

    #[test]
    fn evaluate_animations_colour_only() {
        let colour = ColourAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_colour: [255, 0, 0, 255],
            end_colour: [0, 255, 0, 255],
        };
        let state = evaluate_animations(None, Some(&colour), 0.5);
        assert!((state.opacity - 1.0).abs() < f32::EPSILON);
        assert!((state.colour[0] as i32 - 127).unsigned_abs() <= 1);
        assert!((state.colour[1] as i32 - 127).unsigned_abs() <= 1);
    }

    #[test]
    fn evaluate_animations_both() {
        let fade = FadeAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_opacity: 0.0,
            end_opacity: 1.0,
        };
        let colour = ColourAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_colour: [255, 255, 255, 255],
            end_colour: [128, 128, 128, 255],
        };
        let state = evaluate_animations(Some(&fade), Some(&colour), 0.5);
        assert!((state.opacity - 0.5).abs() < f32::EPSILON);
        // Colour at midpoint: (255 + 128) / 2 ≈ 191
        assert!((state.colour[0] as i32 - 191).unsigned_abs() <= 1);
    }

    #[test]
    fn evaluate_animations_deterministic() {
        let fade = FadeAnimation {
            start_time_secs: 0.0,
            end_time_secs: 2.0,
            start_opacity: 0.0,
            end_opacity: 1.0,
        };
        let a = evaluate_animations(Some(&fade), None, 0.7);
        let b = evaluate_animations(Some(&fade), None, 0.7);
        assert_eq!(a.opacity, b.opacity);
        assert_eq!(a.colour, b.colour);
    }

    // ------------------------------------------------------------------
    // AnimationState tests
    // ------------------------------------------------------------------

    #[test]
    fn animation_state_default() {
        let state = AnimationState::default();
        assert!((state.opacity - 1.0).abs() < f32::EPSILON);
        assert_eq!(state.colour, [255, 255, 255, 255]);
    }

    #[test]
    fn animation_state_clone() {
        let state = AnimationState {
            opacity: 0.5,
            colour: [100, 150, 200, 255],
        };
        let cloned = state;
        assert_eq!(state, cloned);
    }

    #[test]
    fn animation_state_copy() {
        let state = AnimationState {
            opacity: 0.5,
            colour: [100, 150, 200, 255],
        };
        let copied: AnimationState = state;
        assert_eq!(state, copied);
    }

    // ------------------------------------------------------------------
    // apply_animation_to_colour tests
    // ------------------------------------------------------------------

    #[test]
    fn apply_animation_identity() {
        let state = AnimationState::default();
        let result = apply_animation_to_colour([255, 128, 64, 200], &state);
        assert_eq!(result, [255, 128, 64, 200]);
    }

    #[test]
    fn apply_animation_zero_opacity() {
        let state = AnimationState {
            opacity: 0.0,
            colour: [255, 255, 255, 255],
        };
        let result = apply_animation_to_colour([255, 128, 64, 200], &state);
        assert_eq!(result[3], 0);
    }

    #[test]
    fn apply_animation_half_opacity() {
        let state = AnimationState {
            opacity: 0.5,
            colour: [255, 255, 255, 255],
        };
        let result = apply_animation_to_colour([255, 128, 64, 200], &state);
        assert_eq!(result[0], 255);
        assert_eq!(result[3], 100);
    }

    #[test]
    fn apply_animation_colour_tint() {
        let state = AnimationState {
            opacity: 1.0,
            colour: [128, 255, 128, 255],
        };
        let result = apply_animation_to_colour([255, 255, 255, 255], &state);
        assert!((result[0] as i32 - 128).unsigned_abs() <= 1);
        assert_eq!(result[1], 255);
        assert!((result[2] as i32 - 128).unsigned_abs() <= 1);
    }

    #[test]
    fn apply_animation_zero_colour() {
        let state = AnimationState {
            opacity: 1.0,
            colour: [0, 0, 0, 255],
        };
        let result = apply_animation_to_colour([255, 128, 64, 200], &state);
        assert_eq!(result[0], 0);
        assert_eq!(result[1], 0);
        assert_eq!(result[2], 0);
        assert_eq!(result[3], 200);
    }

    #[test]
    fn apply_animation_deterministic() {
        let state = AnimationState {
            opacity: 0.3,
            colour: [200, 100, 50, 255],
        };
        let a = apply_animation_to_colour([128, 128, 128, 128], &state);
        let b = apply_animation_to_colour([128, 128, 128, 128], &state);
        assert_eq!(a, b);
    }

    // ------------------------------------------------------------------
    // FadeAnimation - extended edge cases
    // ------------------------------------------------------------------

    #[test]
    fn fade_zero_to_one_full_range() {
        let anim = FadeAnimation {
            start_time_secs: 0.0,
            end_time_secs: 10.0,
            start_opacity: 0.0,
            end_opacity: 1.0,
        };
        assert!((evaluate_fade(&anim, 0.0) - 0.0).abs() < f32::EPSILON);
        assert!((evaluate_fade(&anim, 2.5) - 0.25).abs() < f32::EPSILON);
        assert!((evaluate_fade(&anim, 5.0) - 0.5).abs() < f32::EPSILON);
        assert!((evaluate_fade(&anim, 7.5) - 0.75).abs() < f32::EPSILON);
        assert!((evaluate_fade(&anim, 10.0) - 1.0).abs() < f32::EPSILON);
    }

    #[test]
    fn fade_negative_values() {
        let anim = FadeAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_opacity: -1.0,
            end_opacity: 2.0,
        };
        assert!((evaluate_fade(&anim, 0.5) - 0.5).abs() < f32::EPSILON);
    }

    // ------------------------------------------------------------------
    // ColourAnimation - extended edge cases
    // ------------------------------------------------------------------

    #[test]
    fn colour_full_red_to_blue() {
        let anim = ColourAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_colour: [255, 0, 0, 255],
            end_colour: [0, 0, 255, 255],
        };
        let quarter = evaluate_colour(&anim, 0.25);
        assert!((quarter[0] as i32 - 191).unsigned_abs() <= 1);
        assert_eq!(quarter[1], 0);
        assert!((quarter[2] as i32 - 64).unsigned_abs() <= 1);
    }

    #[test]
    fn colour_preserves_alpha_range() {
        let anim = ColourAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_colour: [0, 0, 0, 0],
            end_colour: [0, 0, 0, 255],
        };
        let result = evaluate_colour(&anim, 0.5);
        // Alpha should be interpolated to ~127
        assert!((result[3] as i32 - 127).unsigned_abs() <= 1);
    }

    // ------------------------------------------------------------------
    // Architecture compliance tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_production_code() {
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
            if trimmed.starts_with("//") || trimmed.starts_with('#') {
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
    fn no_expect_in_production_code() {
        let source = include_str!("animation.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.starts_with('#') {
                continue;
            }
            assert!(
                !trimmed.contains(".expect("),
                "animation.rs line {}: expect() in production code: {}",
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

    #[test]
    fn no_tokio_in_source() {
        let source = include_str!("animation.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("tokio"),
            "animation.rs must not import tokio"
        );
    }

    #[test]
    fn no_anyhow_in_source() {
        let source = include_str!("animation.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("anyhow"),
            "animation.rs must not import anyhow"
        );
    }

    #[test]
    fn no_fixme_in_source() {
        let source = include_str!("animation.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("FIXME"),
            "animation.rs must not contain FIXME"
        );
    }
}
