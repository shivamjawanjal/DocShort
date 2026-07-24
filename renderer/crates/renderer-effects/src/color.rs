//! Color adjustment effects.
//!
//! This module implements color-manipulation effects that operate
//! on per-pixel RGB channels:
//!
//! - **Brightness** — linear scaling of RGB channels
//! - **Contrast** — scaling around midpoint
//! - **Saturation** — blend between grayscale and original
//! - **Gamma** — power-law correction
//! - **Color Overlay** — solid color with alpha blend
//! - **Tint** — blend toward a target color
//! - **Grayscale** — luminance-weighted desaturation
//! - **Invert** — channel complement
//! - **Sepia** — warm-tone tone mapping
//!
//! All operations are deterministic and use `f64` arithmetic
//! with `round().clamp()` for `u8` output.

use crate::context::EffectContext;
use crate::effect::{
    BrightnessParams, ColorOverlayParams, ContrastParams, GammaParams, SaturationParams, TintParams,
};

/// Adjusts brightness by scaling RGB channels.
///
/// `out = in * factor`. A factor of 1.0 leaves the image unchanged.
pub fn apply_brightness(pixels: &[u8], ctx: &EffectContext, params: &BrightnessParams) -> Vec<u8> {
    let total = ctx.byte_len();
    if total == 0 || pixels.len() < total {
        return pixels.to_vec();
    }
    let factor = params.factor;
    let mut result = Vec::with_capacity(total);
    for chunk in pixels.chunks_exact(4) {
        result.push((chunk[0] as f64 * factor).round().clamp(0.0, 255.0) as u8);
        result.push((chunk[1] as f64 * factor).round().clamp(0.0, 255.0) as u8);
        result.push((chunk[2] as f64 * factor).round().clamp(0.0, 255.0) as u8);
        result.push(chunk[3]);
    }
    result
}

/// Adjusts contrast by scaling around the midpoint.
///
/// `out = (in - 0.5) * factor + 0.5`. A factor of 1.0 leaves
/// the image unchanged.
pub fn apply_contrast(pixels: &[u8], ctx: &EffectContext, params: &ContrastParams) -> Vec<u8> {
    let total = ctx.byte_len();
    if total == 0 || pixels.len() < total {
        return pixels.to_vec();
    }
    let factor = params.factor;
    let mut result = Vec::with_capacity(total);
    for chunk in pixels.chunks_exact(4) {
        for &c in &chunk[0..3] {
            let v = (c as f64 / 255.0 - 0.5) * factor + 0.5;
            result.push((v * 255.0).round().clamp(0.0, 255.0) as u8);
        }
        result.push(chunk[3]);
    }
    result
}

/// Adjusts saturation by blending with grayscale.
///
/// `factor` of 0.0 produces grayscale, 1.0 leaves unchanged,
/// values > 1.0 increase saturation.
pub fn apply_saturation(pixels: &[u8], ctx: &EffectContext, params: &SaturationParams) -> Vec<u8> {
    let total = ctx.byte_len();
    if total == 0 || pixels.len() < total {
        return pixels.to_vec();
    }
    let factor = params.factor;
    let mut result = Vec::with_capacity(total);
    for chunk in pixels.chunks_exact(4) {
        let r = chunk[0] as f64;
        let g = chunk[1] as f64;
        let b = chunk[2] as f64;
        // Luminance weights
        let gray = 0.2126 * r + 0.7152 * g + 0.0722 * b;
        let out_r = gray + (r - gray) * factor;
        let out_g = gray + (g - gray) * factor;
        let out_b = gray + (b - gray) * factor;
        result.push(out_r.round().clamp(0.0, 255.0) as u8);
        result.push(out_g.round().clamp(0.0, 255.0) as u8);
        result.push(out_b.round().clamp(0.0, 255.0) as u8);
        result.push(chunk[3]);
    }
    result
}

/// Applies gamma correction.
///
/// `out = pow(in, 1/gamma)`. Gamma of 1.0 leaves the image
/// unchanged. Values < 1.0 darken, values > 1.0 lighten.
pub fn apply_gamma(pixels: &[u8], ctx: &EffectContext, params: &GammaParams) -> Vec<u8> {
    let total = ctx.byte_len();
    if total == 0 || pixels.len() < total {
        return pixels.to_vec();
    }
    let gamma = params.gamma.max(0.001); // avoid division by zero
    let inv_gamma = 1.0 / gamma;
    let mut result = Vec::with_capacity(total);
    for chunk in pixels.chunks_exact(4) {
        for &c in &chunk[0..3] {
            let v = (c as f64 / 255.0).powf(inv_gamma);
            result.push((v * 255.0).round().clamp(0.0, 255.0) as u8);
        }
        result.push(chunk[3]);
    }
    result
}

/// Blends a solid color over the image with the given opacity.
///
/// Uses standard alpha compositing (Porter-Duff "over").
pub fn apply_color_overlay(
    pixels: &[u8],
    ctx: &EffectContext,
    params: &ColorOverlayParams,
) -> Vec<u8> {
    let total = ctx.byte_len();
    if total == 0 || pixels.len() < total {
        return pixels.to_vec();
    }
    let oa = params.opacity.clamp(0.0, 1.0);
    let cr = params.color[0] as f64;
    let cg = params.color[1] as f64;
    let cb = params.color[2] as f64;
    let mut result = Vec::with_capacity(total);
    for chunk in pixels.chunks_exact(4) {
        let sa = chunk[3] as f64 / 255.0;
        let da = oa;
        let out_a = da + sa * (1.0 - da);
        let out_r = if out_a > f64::EPSILON {
            (cr * da + chunk[0] as f64 * sa * (1.0 - da)) / out_a
        } else {
            0.0
        };
        let out_g = if out_a > f64::EPSILON {
            (cg * da + chunk[1] as f64 * sa * (1.0 - da)) / out_a
        } else {
            0.0
        };
        let out_b = if out_a > f64::EPSILON {
            (cb * da + chunk[2] as f64 * sa * (1.0 - da)) / out_a
        } else {
            0.0
        };
        result.push((out_r * 255.0).round().clamp(0.0, 255.0) as u8);
        result.push((out_g * 255.0).round().clamp(0.0, 255.0) as u8);
        result.push((out_b * 255.0).round().clamp(0.0, 255.0) as u8);
        result.push((out_a * 255.0).round().clamp(0.0, 255.0) as u8);
    }
    result
}

/// Blends the image toward a target color.
///
/// `strength` of 0.0 leaves the image unchanged, 1.0 fully
/// replaces with the tint color.
pub fn apply_tint(pixels: &[u8], ctx: &EffectContext, params: &TintParams) -> Vec<u8> {
    let total = ctx.byte_len();
    if total == 0 || pixels.len() < total {
        return pixels.to_vec();
    }
    let strength = params.strength.clamp(0.0, 1.0);
    let cr = params.color[0] as f64;
    let cg = params.color[1] as f64;
    let cb = params.color[2] as f64;
    let mut result = Vec::with_capacity(total);
    for chunk in pixels.chunks_exact(4) {
        let r = chunk[0] as f64;
        let g = chunk[1] as f64;
        let b = chunk[2] as f64;
        result.push((r + (cr - r) * strength).round().clamp(0.0, 255.0) as u8);
        result.push((g + (cg - g) * strength).round().clamp(0.0, 255.0) as u8);
        result.push((b + (cb - b) * strength).round().clamp(0.0, 255.0) as u8);
        result.push(chunk[3]);
    }
    result
}

/// Converts to grayscale using luminance weights.
pub fn apply_grayscale(pixels: &[u8], ctx: &EffectContext) -> Vec<u8> {
    let total = ctx.byte_len();
    if total == 0 || pixels.len() < total {
        return pixels.to_vec();
    }
    let mut result = Vec::with_capacity(total);
    for chunk in pixels.chunks_exact(4) {
        let r = chunk[0] as f64;
        let g = chunk[1] as f64;
        let b = chunk[2] as f64;
        let gray = (0.2126 * r + 0.7152 * g + 0.0722 * b)
            .round()
            .clamp(0.0, 255.0) as u8;
        result.push(gray);
        result.push(gray);
        result.push(gray);
        result.push(chunk[3]);
    }
    result
}

/// Inverts RGB channels (complement).
pub fn apply_invert(pixels: &[u8], ctx: &EffectContext) -> Vec<u8> {
    let total = ctx.byte_len();
    if total == 0 || pixels.len() < total {
        return pixels.to_vec();
    }
    let mut result = Vec::with_capacity(total);
    for chunk in pixels.chunks_exact(4) {
        result.push(255 - chunk[0]);
        result.push(255 - chunk[1]);
        result.push(255 - chunk[2]);
        result.push(chunk[3]);
    }
    result
}

/// Applies a sepia tone filter.
///
/// Uses the standard sepia matrix transformation:
/// ```text
/// R' = 0.393R + 0.769G + 0.189B
/// G' = 0.349R + 0.686G + 0.168B
/// B' = 0.272R + 0.534G + 0.131B
/// ```
pub fn apply_sepia(pixels: &[u8], ctx: &EffectContext) -> Vec<u8> {
    let total = ctx.byte_len();
    if total == 0 || pixels.len() < total {
        return pixels.to_vec();
    }
    let mut result = Vec::with_capacity(total);
    for chunk in pixels.chunks_exact(4) {
        let r = chunk[0] as f64;
        let g = chunk[1] as f64;
        let b = chunk[2] as f64;
        let sr = 0.393 * r + 0.769 * g + 0.189 * b;
        let sg = 0.349 * r + 0.686 * g + 0.168 * b;
        let sb = 0.272 * r + 0.534 * g + 0.131 * b;
        result.push(sr.round().clamp(0.0, 255.0) as u8);
        result.push(sg.round().clamp(0.0, 255.0) as u8);
        result.push(sb.round().clamp(0.0, 255.0) as u8);
        result.push(chunk[3]);
    }
    result
}

#[cfg(test)]
mod tests {
    use super::*;

    fn solid_frame(w: u32, h: u32, color: [u8; 4]) -> Vec<u8> {
        let mut pixels = vec![0u8; (w * h * 4) as usize];
        for chunk in pixels.chunks_exact_mut(4) {
            chunk.copy_from_slice(&color);
        }
        pixels
    }

    // ------------------------------------------------------------------
    // Brightness tests
    // ------------------------------------------------------------------

    #[test]
    fn brightness_identity() {
        let pixels = solid_frame(5, 5, [128, 128, 128, 255]);
        let ctx = EffectContext::new(5, 5);
        let result = apply_brightness(&pixels, &ctx, &BrightnessParams { factor: 1.0 });
        assert_eq!(result, pixels);
    }

    #[test]
    fn brightness_double() {
        let pixels = solid_frame(2, 2, [100, 100, 100, 255]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_brightness(&pixels, &ctx, &BrightnessParams { factor: 2.0 });
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], 200);
        }
    }

    #[test]
    fn brightness_zero() {
        let pixels = solid_frame(2, 2, [100, 100, 100, 255]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_brightness(&pixels, &ctx, &BrightnessParams { factor: 0.0 });
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], 0);
            assert_eq!(chunk[3], 255); // alpha preserved
        }
    }

    #[test]
    fn brightness_preserves_alpha() {
        let pixels = solid_frame(2, 2, [100, 100, 100, 128]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_brightness(&pixels, &ctx, &BrightnessParams { factor: 2.0 });
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[3], 128);
        }
    }

    #[test]
    fn brightness_clamps_overflow() {
        let pixels = solid_frame(2, 2, [200, 200, 200, 255]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_brightness(&pixels, &ctx, &BrightnessParams { factor: 3.0 });
        // Overflow should be clamped to 255
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], 255);
        }
    }

    // ------------------------------------------------------------------
    // Contrast tests
    // ------------------------------------------------------------------

    #[test]
    fn contrast_identity() {
        let pixels = solid_frame(5, 5, [128, 128, 128, 255]);
        let ctx = EffectContext::new(5, 5);
        let result = apply_contrast(&pixels, &ctx, &ContrastParams { factor: 1.0 });
        assert_eq!(result, pixels);
    }

    #[test]
    fn contrast_high() {
        let pixels = solid_frame(2, 2, [100, 150, 200, 255]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_contrast(&pixels, &ctx, &ContrastParams { factor: 2.0 });
        // Dark channels should get darker, bright channels brighter
        assert!(result[0] < 100 || result[2] > 200);
    }

    #[test]
    fn contrast_zero_grey() {
        let pixels = solid_frame(2, 2, [100, 200, 50, 255]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_contrast(&pixels, &ctx, &ContrastParams { factor: 0.0 });
        // factor=0 → all channels → 128 (midpoint)
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], 128);
            assert_eq!(chunk[1], 128);
            assert_eq!(chunk[2], 128);
        }
    }

    // ------------------------------------------------------------------
    // Saturation tests
    // ------------------------------------------------------------------

    #[test]
    fn saturation_identity() {
        let pixels = solid_frame(5, 5, [128, 64, 32, 255]);
        let ctx = EffectContext::new(5, 5);
        let result = apply_saturation(&pixels, &ctx, &SaturationParams { factor: 1.0 });
        assert_eq!(result, pixels);
    }

    #[test]
    fn saturation_zero_grayscale() {
        let pixels = solid_frame(2, 2, [200, 100, 50, 255]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_saturation(&pixels, &ctx, &SaturationParams { factor: 0.0 });
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], chunk[1]);
            assert_eq!(chunk[1], chunk[2]);
        }
    }

    // ------------------------------------------------------------------
    // Gamma tests
    // ------------------------------------------------------------------

    #[test]
    fn gamma_identity() {
        let pixels = solid_frame(5, 5, [128, 128, 128, 255]);
        let ctx = EffectContext::new(5, 5);
        let result = apply_gamma(&pixels, &ctx, &GammaParams { gamma: 1.0 });
        assert_eq!(result, pixels);
    }

    #[test]
    fn gamma_darken() {
        let pixels = solid_frame(2, 2, [200, 200, 200, 255]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_gamma(&pixels, &ctx, &GammaParams { gamma: 0.5 });
        for chunk in result.chunks_exact(4) {
            assert!(chunk[0] < 200);
        }
    }

    #[test]
    fn gamma_lighten() {
        let pixels = solid_frame(2, 2, [100, 100, 100, 255]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_gamma(&pixels, &ctx, &GammaParams { gamma: 2.0 });
        for chunk in result.chunks_exact(4) {
            assert!(chunk[0] > 100);
        }
    }

    // ------------------------------------------------------------------
    // Color overlay tests
    // ------------------------------------------------------------------

    #[test]
    fn color_overlay_full_opacity() {
        let pixels = solid_frame(2, 2, [255, 0, 0, 255]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_color_overlay(
            &pixels,
            &ctx,
            &ColorOverlayParams {
                color: [0, 0, 255],
                opacity: 1.0,
            },
        );
        // Full opacity overlay should produce the overlay color
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], 0);
            assert_eq!(chunk[2], 255);
        }
    }

    #[test]
    fn color_overlay_zero_opacity() {
        let pixels = solid_frame(2, 2, [255, 0, 0, 255]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_color_overlay(
            &pixels,
            &ctx,
            &ColorOverlayParams {
                color: [0, 0, 255],
                opacity: 0.0,
            },
        );
        assert_eq!(result, pixels);
    }

    // ------------------------------------------------------------------
    // Tint tests
    // ------------------------------------------------------------------

    #[test]
    fn tint_zero_strength() {
        let pixels = solid_frame(2, 2, [100, 200, 50, 255]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_tint(
            &pixels,
            &ctx,
            &TintParams {
                color: [255, 0, 0],
                strength: 0.0,
            },
        );
        assert_eq!(result, pixels);
    }

    #[test]
    fn tint_full_strength() {
        let pixels = solid_frame(2, 2, [100, 200, 50, 255]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_tint(
            &pixels,
            &ctx,
            &TintParams {
                color: [255, 0, 0],
                strength: 1.0,
            },
        );
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], 255);
            assert_eq!(chunk[1], 0);
            assert_eq!(chunk[2], 0);
        }
    }

    // ------------------------------------------------------------------
    // Grayscale tests
    // ------------------------------------------------------------------

    #[test]
    fn grayscale_converts() {
        let pixels = solid_frame(2, 2, [255, 0, 0, 255]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_grayscale(&pixels, &ctx);
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], chunk[1]);
            assert_eq!(chunk[1], chunk[2]);
        }
    }

    #[test]
    fn grayscale_preserves_alpha() {
        let pixels = solid_frame(2, 2, [255, 0, 0, 128]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_grayscale(&pixels, &ctx);
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[3], 128);
        }
    }

    // ------------------------------------------------------------------
    // Invert tests
    // ------------------------------------------------------------------

    #[test]
    fn invert_white_to_black() {
        let pixels = solid_frame(2, 2, [255, 255, 255, 255]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_invert(&pixels, &ctx);
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], 0);
            assert_eq!(chunk[1], 0);
            assert_eq!(chunk[2], 0);
        }
    }

    #[test]
    fn invert_double_is_identity() {
        let pixels = solid_frame(2, 2, [100, 150, 200, 255]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_invert(&pixels, &ctx);
        let result2 = apply_invert(&result, &ctx);
        assert_eq!(result2, pixels);
    }

    #[test]
    fn invert_preserves_alpha() {
        let pixels = solid_frame(2, 2, [255, 0, 0, 128]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_invert(&pixels, &ctx);
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[3], 128);
        }
    }

    // ------------------------------------------------------------------
    // Sepia tests
    // ------------------------------------------------------------------

    #[test]
    fn sepia_produces_warm_tones() {
        let pixels = solid_frame(2, 2, [200, 200, 200, 255]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_sepia(&pixels, &ctx);
        // Sepia should produce warmer tones (R > B)
        for chunk in result.chunks_exact(4) {
            assert!(chunk[0] >= chunk[2], "R should be >= B for warm tones");
        }
    }

    #[test]
    fn sepia_preserves_alpha() {
        let pixels = solid_frame(2, 2, [200, 200, 200, 128]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_sepia(&pixels, &ctx);
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[3], 128);
        }
    }

    // ------------------------------------------------------------------
    // Empty / edge case tests
    // ------------------------------------------------------------------

    #[test]
    fn color_effects_empty() {
        let ctx = EffectContext::new(0, 0);
        let params = BrightnessParams { factor: 1.5 };
        let result = apply_brightness(&[], &ctx, &params);
        assert!(result.is_empty());
    }

    #[test]
    fn color_effects_undersized() {
        let ctx = EffectContext::new(10, 10);
        let params = BrightnessParams { factor: 1.5 };
        let result = apply_brightness(&[0u8; 8], &ctx, &params);
        assert_eq!(result, [0u8; 8]);
    }

    // ------------------------------------------------------------------
    // Determinism tests
    // ------------------------------------------------------------------

    #[test]
    fn brightness_deterministic() {
        let pixels = solid_frame(10, 10, [128, 64, 32, 200]);
        let ctx = EffectContext::new(10, 10);
        let params = BrightnessParams { factor: 1.5 };
        let r1 = apply_brightness(&pixels, &ctx, &params);
        let r2 = apply_brightness(&pixels, &ctx, &params);
        assert_eq!(r1, r2);
    }

    #[test]
    fn sepia_deterministic() {
        let pixels = solid_frame(10, 10, [128, 64, 32, 200]);
        let ctx = EffectContext::new(10, 10);
        let r1 = apply_sepia(&pixels, &ctx);
        let r2 = apply_sepia(&pixels, &ctx);
        assert_eq!(r1, r2);
    }

    #[test]
    fn all_color_effects_10_runs() {
        let pixels = solid_frame(8, 8, [128, 100, 80, 200]);
        let ctx = EffectContext::new(8, 8);

        let b_params = BrightnessParams { factor: 1.3 };
        let baseline = apply_brightness(&pixels, &ctx, &b_params);
        for i in 0..10 {
            assert_eq!(
                apply_brightness(&pixels, &ctx, &b_params),
                baseline,
                "brightness run {i}"
            );
        }

        let baseline = apply_grayscale(&pixels, &ctx);
        for i in 0..10 {
            assert_eq!(
                apply_grayscale(&pixels, &ctx),
                baseline,
                "grayscale run {i}"
            );
        }

        let baseline = apply_invert(&pixels, &ctx);
        for i in 0..10 {
            assert_eq!(apply_invert(&pixels, &ctx), baseline, "invert run {i}");
        }

        let baseline = apply_sepia(&pixels, &ctx);
        for i in 0..10 {
            assert_eq!(apply_sepia(&pixels, &ctx), baseline, "sepia run {i}");
        }
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("color.rs");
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
                "color.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("color.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "color.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_color_module() {
        let source = include_str!("color.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "color.rs must not contain unsafe in production code"
        );
    }
}
