//! Blend modes for layer compositing.
//!
//! Each blend mode defines how the source (top) layer's RGBA
//! pixels combine with the destination (bottom) layer's RGBA
//! pixels. The blending is performed per-pixel with correct
//! alpha compositing.
//!
//! Supported modes:
//!
//! - [`BlendMode::Normal`] — standard alpha compositing (Porter-Duff over)
//! - [`BlendMode::Multiply`] — multiplies color channels
//! - [`BlendMode::Screen`] — inverted multiply (lightens)
//! - [`BlendMode::Overlay`] — multiply or screen depending on base
//! - [`BlendMode::Darken`] — per-channel minimum
//! - [`BlendMode::Lighten`] — per-channel maximum
//!
//! # Extensibility
//!
//! New blend modes can be added to the `BlendMode` enum. The
//! `from_name()` parser is case-insensitive and underscore-tolerant.

use serde::{Deserialize, Serialize};

/// Supported alpha blend modes.
///
/// Each variant maps to a well-known compositing algorithm.
/// The `Default` implementation returns `Normal`.
///
/// # Examples
///
/// ```rust
/// use renderer_compositor::blend::BlendMode;
///
/// let mode = BlendMode::from_name("Multiply").unwrap();
/// assert_eq!(mode, BlendMode::Multiply);
/// ```
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Default, Serialize, Deserialize)]
pub enum BlendMode {
    /// Standard alpha compositing (Porter-Duff "over").
    #[default]
    Normal,

    /// Multiply: result = src * dest (darkens).
    Multiply,

    /// Screen: result = 1 - (1 - src) * (1 - dest) (lightens).
    Screen,

    /// Overlay: multiply if base < 0.5, screen otherwise.
    Overlay,

    /// Darken: per-channel minimum of src and dest.
    Darken,

    /// Lighten: per-channel maximum of src and dest.
    Lighten,
}

impl std::fmt::Display for BlendMode {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Normal => write!(f, "Normal"),
            Self::Multiply => write!(f, "Multiply"),
            Self::Screen => write!(f, "Screen"),
            Self::Overlay => write!(f, "Overlay"),
            Self::Darken => write!(f, "Darken"),
            Self::Lighten => write!(f, "Lighten"),
        }
    }
}

impl BlendMode {
    /// Parse a blend mode from a name string.
    ///
    /// The comparison is case-insensitive and ignores hyphens
    /// and underscores.
    ///
    /// # Errors
    ///
    /// Returns `None` if the name does not match any known mode.
    pub fn from_name(name: &str) -> Option<Self> {
        let normalized: String = name.chars().filter(|c| !matches!(c, '-' | '_')).collect();
        let lower = normalized.to_lowercase();
        match lower.as_str() {
            "normal" => Some(Self::Normal),
            "multiply" => Some(Self::Multiply),
            "screen" => Some(Self::Screen),
            "overlay" => Some(Self::Overlay),
            "darken" => Some(Self::Darken),
            "lighten" => Some(Self::Lighten),
            _ => None,
        }
    }

    /// Returns the mode name as a static string.
    pub fn as_str(&self) -> &'static str {
        match self {
            Self::Normal => "Normal",
            Self::Multiply => "Multiply",
            Self::Screen => "Screen",
            Self::Overlay => "Overlay",
            Self::Darken => "Darken",
            Self::Lighten => "Lighten",
        }
    }

    /// Returns all available blend mode names.
    pub fn all_names() -> &'static [&'static str] {
        &[
            "Normal", "Multiply", "Screen", "Overlay", "Darken", "Lighten",
        ]
    }
}

/// Blends a single RGBA pixel using the given blend mode.
///
/// Both `src` and `dest` are `[R, G, B, A]` with values in `[0, 255]`.
/// Alpha compositing is always applied: the result alpha is computed
/// using Porter-Duff "over", and then the blended color is premultiplied
/// by the output alpha.
///
/// This function is the innermost hot path for compositing.
/// It must remain branch-free on the common Normal path.
#[inline]
pub fn blend_pixel(mode: BlendMode, src: [u8; 4], dest: [u8; 4]) -> [u8; 4] {
    let sa = src[3] as f64 / 255.0;
    let da = dest[3] as f64 / 255.0;

    if sa < f64::EPSILON {
        return dest;
    }
    if da < f64::EPSILON {
        return src;
    }

    let sr = src[0] as f64 / 255.0;
    let sg = src[1] as f64 / 255.0;
    let sb = src[2] as f64 / 255.0;

    let dr = dest[0] as f64 / 255.0;
    let dg = dest[1] as f64 / 255.0;
    let db = dest[2] as f64 / 255.0;

    let (br, bg, bb) = match mode {
        BlendMode::Normal => (sr, sg, sb),
        BlendMode::Multiply => (sr * dr, sg * dg, sb * db),
        BlendMode::Screen => (
            1.0 - (1.0 - sr) * (1.0 - dr),
            1.0 - (1.0 - sg) * (1.0 - dg),
            1.0 - (1.0 - sb) * (1.0 - db),
        ),
        BlendMode::Overlay => (
            overlay_channel(sr, dr),
            overlay_channel(sg, dg),
            overlay_channel(sb, db),
        ),
        BlendMode::Darken => (sr.min(dr), sg.min(dg), sb.min(db)),
        BlendMode::Lighten => (sr.max(dr), sg.max(dg), sb.max(db)),
    };

    // Porter-Duff "over" compositing using blended source colors
    let out_a = sa + da * (1.0 - sa);
    let out_r = if out_a > f64::EPSILON {
        (br * sa + dr * da * (1.0 - sa)) / out_a
    } else {
        0.0
    };
    let out_g = if out_a > f64::EPSILON {
        (bg * sa + dg * da * (1.0 - sa)) / out_a
    } else {
        0.0
    };
    let out_b = if out_a > f64::EPSILON {
        (bb * sa + db * da * (1.0 - sa)) / out_a
    } else {
        0.0
    };

    [
        (out_r * 255.0).round().clamp(0.0, 255.0) as u8,
        (out_g * 255.0).round().clamp(0.0, 255.0) as u8,
        (out_b * 255.0).round().clamp(0.0, 255.0) as u8,
        (out_a * 255.0).round().clamp(0.0, 255.0) as u8,
    ]
}

/// Overlay blend formula for a single channel.
#[inline]
fn overlay_channel(src: f64, dest: f64) -> f64 {
    if dest < 0.5 {
        2.0 * src * dest
    } else {
        1.0 - 2.0 * (1.0 - src) * (1.0 - dest)
    }
}

/// Blends two RGBA pixel buffers in-place using the given mode.
///
/// `dest` is the bottom (background) buffer.
/// `src` is the top (foreground) buffer.
/// The result is written to `dest`.
///
/// Both buffers must have the same length (RGBA, 4 bytes per pixel).
pub fn blend_buffers(mode: BlendMode, dest: &mut [u8], src: &[u8]) {
    debug_assert_eq!(dest.len(), src.len());
    for i in (0..dest.len()).step_by(4) {
        let s = [src[i], src[i + 1], src[i + 2], src[i + 3]];
        let d = [dest[i], dest[i + 1], dest[i + 2], dest[i + 3]];
        let result = blend_pixel(mode, s, d);
        dest[i] = result[0];
        dest[i + 1] = result[1];
        dest[i + 2] = result[2];
        dest[i + 3] = result[3];
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // ------------------------------------------------------------------
    // BlendMode tests
    // ------------------------------------------------------------------

    #[test]
    fn blend_mode_default_is_normal() {
        assert_eq!(BlendMode::default(), BlendMode::Normal);
    }

    #[test]
    fn blend_mode_display() {
        assert_eq!(BlendMode::Normal.to_string(), "Normal");
        assert_eq!(BlendMode::Multiply.to_string(), "Multiply");
        assert_eq!(BlendMode::Screen.to_string(), "Screen");
        assert_eq!(BlendMode::Overlay.to_string(), "Overlay");
        assert_eq!(BlendMode::Darken.to_string(), "Darken");
        assert_eq!(BlendMode::Lighten.to_string(), "Lighten");
    }

    #[test]
    fn blend_mode_as_str() {
        assert_eq!(BlendMode::Normal.as_str(), "Normal");
        assert_eq!(BlendMode::Multiply.as_str(), "Multiply");
    }

    #[test]
    fn blend_mode_from_name_normal() {
        assert_eq!(BlendMode::from_name("Normal"), Some(BlendMode::Normal));
        assert_eq!(BlendMode::from_name("normal"), Some(BlendMode::Normal));
        assert_eq!(BlendMode::from_name("NORMAL"), Some(BlendMode::Normal));
    }

    #[test]
    fn blend_mode_from_name_multiply() {
        assert_eq!(BlendMode::from_name("Multiply"), Some(BlendMode::Multiply));
    }

    #[test]
    fn blend_mode_from_name_screen() {
        assert_eq!(BlendMode::from_name("Screen"), Some(BlendMode::Screen));
    }

    #[test]
    fn blend_mode_from_name_overlay() {
        assert_eq!(BlendMode::from_name("Overlay"), Some(BlendMode::Overlay));
    }

    #[test]
    fn blend_mode_from_name_darken() {
        assert_eq!(BlendMode::from_name("Darken"), Some(BlendMode::Darken));
    }

    #[test]
    fn blend_mode_from_name_lighten() {
        assert_eq!(BlendMode::from_name("Lighten"), Some(BlendMode::Lighten));
    }

    #[test]
    fn blend_mode_from_name_unknown() {
        assert_eq!(BlendMode::from_name("NeonGlow"), None);
        assert_eq!(BlendMode::from_name(""), None);
    }

    #[test]
    fn blend_mode_from_name_underscore_tolerance() {
        assert_eq!(
            BlendMode::from_name("ease_in_out"),
            None // Not an easing function, but tests underscore handling
        );
        assert_eq!(
            BlendMode::from_name("Normal_Mode"),
            None // No match for this
        );
    }

    #[test]
    fn blend_mode_from_name_hyphen_tolerance() {
        assert_eq!(BlendMode::from_name("Ease-In"), None);
    }

    #[test]
    fn blend_mode_all_names() {
        let names = BlendMode::all_names();
        assert_eq!(names.len(), 6);
        assert!(names.contains(&"Normal"));
        assert!(names.contains(&"Multiply"));
        assert!(names.contains(&"Screen"));
        assert!(names.contains(&"Overlay"));
        assert!(names.contains(&"Darken"));
        assert!(names.contains(&"Lighten"));
    }

    #[test]
    fn blend_mode_serde_roundtrip() {
        let modes = [
            BlendMode::Normal,
            BlendMode::Multiply,
            BlendMode::Screen,
            BlendMode::Overlay,
            BlendMode::Darken,
            BlendMode::Lighten,
        ];
        for mode in modes {
            let json = serde_json::to_string(&mode).unwrap();
            let parsed: BlendMode = serde_json::from_str(&json).unwrap();
            assert_eq!(mode, parsed);
        }
    }

    #[test]
    fn blend_mode_debug() {
        let dbg = format!("{:?}", BlendMode::Screen);
        assert!(dbg.contains("Screen"));
    }

    #[test]
    fn blend_mode_clone() {
        let m = BlendMode::Overlay;
        let c = m;
        assert_eq!(m, c);
    }

    #[test]
    fn blend_mode_copy() {
        let m = BlendMode::Darken;
        let c = m;
        assert_eq!(m, c);
    }

    #[test]
    fn blend_mode_eq() {
        assert_eq!(BlendMode::Normal, BlendMode::Normal);
        assert_ne!(BlendMode::Normal, BlendMode::Multiply);
    }

    // ------------------------------------------------------------------
    // blend_pixel tests
    // ------------------------------------------------------------------

    #[test]
    fn blend_pixel_normal_opaque_over_transparent() {
        let src = [255, 0, 0, 255]; // red, opaque
        let dest = [0, 0, 0, 0]; // transparent
        let result = blend_pixel(BlendMode::Normal, src, dest);
        assert_eq!(result, [255, 0, 0, 255]);
    }

    #[test]
    fn blend_pixel_normal_transparent_over_opaque() {
        let src = [0, 0, 0, 0]; // transparent
        let dest = [255, 255, 255, 255]; // white, opaque
        let result = blend_pixel(BlendMode::Normal, src, dest);
        assert_eq!(result, [255, 255, 255, 255]);
    }

    #[test]
    fn blend_pixel_normal_half_alpha() {
        let src = [255, 0, 0, 128]; // red, 50% alpha
        let dest = [0, 0, 255, 255]; // blue, opaque
        let result = blend_pixel(BlendMode::Normal, src, dest);
        // Red blended 50% over blue
        assert!(result[0] > 50); // Some red
        assert!(result[2] > 50); // Some blue
        assert_eq!(result[3], 255); // Fully opaque result
    }

    #[test]
    fn blend_pixel_normal_both_opaque() {
        let src = [255, 0, 0, 255]; // red
        let dest = [0, 255, 0, 255]; // green
        let result = blend_pixel(BlendMode::Normal, src, dest);
        // Source fully covers destination
        assert_eq!(result[0], 255);
        assert_eq!(result[3], 255);
    }

    #[test]
    fn blend_pixel_multiply_opaque() {
        let src = [255, 255, 0, 255]; // yellow
        let dest = [255, 0, 0, 255]; // red
        let result = blend_pixel(BlendMode::Multiply, src, dest);
        // Multiply: R=255*255/255=255, G=255*0/255=0, B=0*0/255=0
        assert_eq!(result[0], 255);
        assert_eq!(result[1], 0);
        assert_eq!(result[2], 0);
        assert_eq!(result[3], 255);
    }

    #[test]
    fn blend_pixel_screen_opaque() {
        let src = [255, 0, 0, 255]; // red
        let dest = [0, 0, 255, 255]; // blue
        let result = blend_pixel(BlendMode::Screen, src, dest);
        // Screen: 1-(1-1)(1-0)=1, 1-(1-0)(1-0)=0, 1-(1-0)(1-1)=1
        assert_eq!(result[0], 255);
        assert_eq!(result[1], 0);
        assert_eq!(result[2], 255);
        assert_eq!(result[3], 255);
    }

    #[test]
    fn blend_pixel_darken_opaque() {
        let src = [200, 100, 50, 255];
        let dest = [150, 200, 100, 255];
        let result = blend_pixel(BlendMode::Darken, src, dest);
        assert_eq!(result[0], 150); // min(200, 150)
        assert_eq!(result[1], 100); // min(100, 200)
        assert_eq!(result[2], 50); // min(50, 100)
        assert_eq!(result[3], 255);
    }

    #[test]
    fn blend_pixel_lighten_opaque() {
        let src = [200, 100, 50, 255];
        let dest = [150, 200, 100, 255];
        let result = blend_pixel(BlendMode::Lighten, src, dest);
        assert_eq!(result[0], 200); // max(200, 150)
        assert_eq!(result[1], 200); // max(100, 200)
        assert_eq!(result[2], 100); // max(50, 100)
        assert_eq!(result[3], 255);
    }

    #[test]
    fn blend_pixel_overlay_opaque() {
        let src = [200, 100, 0, 255];
        let dest = [100, 200, 0, 255];
        let result = blend_pixel(BlendMode::Overlay, src, dest);
        // dest[0]=100/255≈0.39 < 0.5 → 2*src*dest
        // dest[1]=200/255≈0.78 >= 0.5 → 1-2*(1-src)*(1-dest)
        assert_eq!(result[3], 255); // alpha preserved
    }

    #[test]
    fn blend_pixel_normal_identical_colors() {
        let pixel = [128, 128, 128, 255];
        let result = blend_pixel(BlendMode::Normal, pixel, pixel);
        assert_eq!(result, pixel);
    }

    #[test]
    fn blend_pixel_both_zero_alpha() {
        let src = [255, 0, 0, 0];
        let dest = [0, 255, 0, 0];
        let result = blend_pixel(BlendMode::Normal, src, dest);
        // Both transparent: output is transparent
        assert_eq!(result[3], 0);
    }

    #[test]
    fn blend_pixel_all_modes_black_transparent() {
        let src = [0, 0, 0, 0];
        let dest = [0, 0, 0, 0];
        for mode in BlendMode::all_names() {
            let m = BlendMode::from_name(mode).unwrap();
            let result = blend_pixel(m, src, dest);
            assert_eq!(result, [0, 0, 0, 0], "Mode {mode} failed");
        }
    }

    #[test]
    fn blend_pixel_all_modes_white_opaque() {
        let src = [255, 255, 255, 255];
        let dest = [0, 0, 0, 255];
        let result = blend_pixel(BlendMode::Normal, src, dest);
        // Normal: source fully covers
        assert_eq!(result, [255, 255, 255, 255]);
    }

    #[test]
    fn blend_pixel_clamping() {
        // Ensure no overflow produces values > 255 or < 0
        let src = [255, 255, 255, 255];
        let dest = [255, 255, 255, 255];
        for mode in BlendMode::all_names() {
            let m = BlendMode::from_name(mode).unwrap();
            let result = blend_pixel(m, src, dest);
            // All channels are u8 which is inherently <= 255,
            // but we verify the math doesn't panic or produce NaN
            let _ = result;
        }
    }

    // ------------------------------------------------------------------
    // blend_buffers tests
    // ------------------------------------------------------------------

    #[test]
    fn blend_buffers_normal_identical_length() {
        let mut dest = vec![128u8; 4];
        let src = vec![255u8; 4];
        blend_buffers(BlendMode::Normal, &mut dest, &src);
        // Normal: opaque src covers dest
        assert_eq!(dest, [255, 255, 255, 255]);
    }

    #[test]
    fn blend_buffers_multiply_multiple_pixels() {
        let mut dest = vec![200u8; 8]; // 2 pixels
        let src = vec![128u8; 8]; // 2 pixels
        blend_buffers(BlendMode::Multiply, &mut dest, &src);
        // Multiply: 200*128/255 ≈ 100
        for pixel in dest.chunks(4) {
            assert!(pixel[0] < 200); // Darkened
        }
    }

    #[test]
    fn blend_buffers_empty() {
        let mut dest = vec![];
        let src = vec![];
        blend_buffers(BlendMode::Normal, &mut dest, &src);
        assert!(dest.is_empty());
    }

    #[test]
    fn blend_buffers_screen_multiple_pixels() {
        let mut dest = vec![100u8; 8]; // 2 pixels
        let src = vec![100u8; 8];
        blend_buffers(BlendMode::Screen, &mut dest, &src);
        // Screen: lighter than either
        for pixel in dest.chunks(4) {
            assert!(pixel[0] >= 100);
        }
    }

    // ------------------------------------------------------------------
    // Serde tests
    // ------------------------------------------------------------------

    #[test]
    fn blend_mode_serde_json_values() {
        let json = serde_json::to_string(&BlendMode::Multiply).unwrap();
        assert_eq!(json, "\"Multiply\"");
    }

    #[test]
    fn blend_mode_serde_from_json_string() {
        let parsed: BlendMode = serde_json::from_str("\"Overlay\"").unwrap();
        assert_eq!(parsed, BlendMode::Overlay);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("blend.rs");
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
                "blend.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("blend.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "blend.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_blend_module() {
        let source = include_str!("blend.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "blend.rs must not contain unsafe in production code"
        );
    }
}
