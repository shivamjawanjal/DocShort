//! Drop shadow effect.
//!
//! The drop shadow renders a blurred, offset silhouette of the
//! opaque pixels behind the original image. The shadow color,
//! opacity, and blur radius are configurable.
//!
//! # Algorithm
//!
//! 1. Extract the alpha channel as the shadow mask.
//! 2. Tint the mask with the shadow color.
//! 3. Blur the tinted mask.
//! 4. Offset the blurred mask by `(offset_x, offset_y)`.
//! 5. Composite the original image over the shadow.

use crate::blur;
use crate::context::EffectContext;
use crate::effect::DropShadowParams;

/// Applies a drop shadow to an RGBA pixel buffer.
///
/// Returns a new pixel buffer with the shadow rendered behind
/// the original image. The output dimensions match the input.
pub fn apply_drop_shadow(pixels: &[u8], ctx: &EffectContext, params: &DropShadowParams) -> Vec<u8> {
    let w = ctx.width() as usize;
    let h = ctx.height() as usize;
    let total = w * h * 4;
    if total == 0 || pixels.len() < total {
        return pixels.to_vec();
    }

    // Step 1: Extract alpha mask and tint with shadow color
    let mut shadow = vec![0u8; total];
    let sc = params.color;
    let shadow_alpha = (params.opacity * 255.0).round().clamp(0.0, 255.0) as u8;
    for i in (0..total).step_by(4) {
        let a = pixels[i + 3];
        // Shadow pixel: shadow color with alpha proportional to source alpha * shadow opacity
        let sa = ((a as f64 / 255.0) * (shadow_alpha as f64 / 255.0) * 255.0).round() as u8;
        shadow[i] = sc[0];
        shadow[i + 1] = sc[1];
        shadow[i + 2] = sc[2];
        shadow[i + 3] = sa;
    }

    // Step 2: Blur the shadow
    let blur_radius = params.blur_radius.max(1.0);
    let shadow = blur::apply_gaussian_blur(&shadow, ctx, blur_radius);

    // Step 3: Offset the shadow
    let mut result = vec![0u8; total];
    let ox = (params.offset_x.round() as i32).max(0) as usize;
    let oy = (params.offset_y.round() as i32).max(0) as usize;

    // Composite shadow underneath original
    for y in 0..h {
        for x in 0..w {
            let dst_idx = (y * w + x) * 4;

            // Shadow pixel (offset)
            let sx = x.saturating_sub(ox);
            let sy = y.saturating_sub(oy);
            let src_idx = (sy * w + sx) * 4;
            let sa = shadow[src_idx + 3] as f64 / 255.0;
            let sr = shadow[src_idx] as f64;
            let sg = shadow[src_idx + 1] as f64;
            let sb = shadow[src_idx + 2] as f64;

            // Original pixel
            let oa = pixels[dst_idx + 3] as f64 / 255.0;
            let or = pixels[dst_idx] as f64;
            let og = pixels[dst_idx + 1] as f64;
            let ob = pixels[dst_idx + 2] as f64;

            // Porter-Duff "over": original over shadow
            let out_a = oa + sa * (1.0 - oa);
            let out_r = if out_a > f64::EPSILON {
                (or * oa + sr * sa * (1.0 - oa)) / out_a
            } else {
                0.0
            };
            let out_g = if out_a > f64::EPSILON {
                (og * oa + sg * sa * (1.0 - oa)) / out_a
            } else {
                0.0
            };
            let out_b = if out_a > f64::EPSILON {
                (ob * oa + sb * sa * (1.0 - oa)) / out_a
            } else {
                0.0
            };

            result[dst_idx] = out_r.round().clamp(0.0, 255.0) as u8;
            result[dst_idx + 1] = out_g.round().clamp(0.0, 255.0) as u8;
            result[dst_idx + 2] = out_b.round().clamp(0.0, 255.0) as u8;
            result[dst_idx + 3] = (out_a * 255.0).round().clamp(0.0, 255.0) as u8;
        }
    }

    result
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::effect::DropShadowParams;

    fn solid_frame(w: u32, h: u32, color: [u8; 4]) -> Vec<u8> {
        let mut pixels = vec![0u8; (w * h * 4) as usize];
        for chunk in pixels.chunks_exact_mut(4) {
            chunk.copy_from_slice(&color);
        }
        pixels
    }

    fn make_shadow_params() -> DropShadowParams {
        DropShadowParams {
            offset_x: 4.0,
            offset_y: 4.0,
            blur_radius: 3.0,
            color: [0, 0, 0],
            opacity: 0.5,
        }
    }

    // ------------------------------------------------------------------
    // Basic tests
    // ------------------------------------------------------------------

    #[test]
    fn drop_shadow_preserves_dimensions() {
        let pixels = solid_frame(10, 10, [255, 0, 0, 255]);
        let ctx = EffectContext::new(10, 10);
        let result = apply_drop_shadow(&pixels, &ctx, &make_shadow_params());
        assert_eq!(result.len(), pixels.len());
    }

    #[test]
    fn drop_shadow_transparent_input() {
        let pixels = solid_frame(5, 5, [255, 0, 0, 0]);
        let ctx = EffectContext::new(5, 5);
        let result = apply_drop_shadow(&pixels, &ctx, &make_shadow_params());
        // All transparent: shadow should also be transparent
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[3], 0);
        }
    }

    #[test]
    fn drop_shadow_opaque_input_has_shadow() {
        // 5x5 frame with opaque center pixel
        let mut pixels = solid_frame(5, 5, [0, 0, 0, 0]);
        pixels[2 * 5 * 4 + 2 * 4] = 255;
        pixels[2 * 5 * 4 + 2 * 4 + 1] = 255;
        pixels[2 * 5 * 4 + 2 * 4 + 2] = 255;
        pixels[2 * 5 * 4 + 2 * 4 + 3] = 255;
        let ctx = EffectContext::new(5, 5);
        let result = apply_drop_shadow(&pixels, &ctx, &make_shadow_params());
        // Result should have some non-zero pixels (shadow + original)
        let has_nonzero = result.iter().any(|&b| b > 0);
        assert!(has_nonzero);
    }

    #[test]
    fn drop_shadow_original_preserved() {
        // The original opaque pixel should remain at its position
        let mut pixels = solid_frame(10, 10, [0, 0, 0, 0]);
        let idx = (5 * 10 + 5) * 4;
        pixels[idx] = 255;
        pixels[idx + 1] = 128;
        pixels[idx + 2] = 64;
        pixels[idx + 3] = 255;
        let ctx = EffectContext::new(10, 10);
        let result = apply_drop_shadow(&pixels, &ctx, &make_shadow_params());
        // Original pixel position should still have the original color
        // (it's composited over the shadow)
        assert_eq!(result[idx], 255);
        assert_eq!(result[idx + 1], 128);
        assert_eq!(result[idx + 2], 64);
        assert_eq!(result[idx + 3], 255);
    }

    #[test]
    fn drop_shadow_zero_offset() {
        let mut pixels = solid_frame(5, 5, [0, 0, 0, 0]);
        pixels[2 * 5 * 4 + 2 * 4 + 3] = 255; // opaque center
        let ctx = EffectContext::new(5, 5);
        let params = DropShadowParams {
            offset_x: 0.0,
            offset_y: 0.0,
            blur_radius: 2.0,
            color: [100, 100, 100],
            opacity: 0.5,
        };
        let result = apply_drop_shadow(&pixels, &ctx, &params);
        assert_eq!(result.len(), pixels.len());
    }

    // ------------------------------------------------------------------
    // Determinism tests
    // ------------------------------------------------------------------

    #[test]
    fn drop_shadow_deterministic() {
        let pixels = solid_frame(10, 10, [200, 100, 50, 200]);
        let ctx = EffectContext::new(10, 10);
        let params = make_shadow_params();
        let r1 = apply_drop_shadow(&pixels, &ctx, &params);
        let r2 = apply_drop_shadow(&pixels, &ctx, &params);
        assert_eq!(r1, r2);
    }

    #[test]
    fn drop_shadow_10_runs_identical() {
        let mut pixels = solid_frame(8, 8, [0, 0, 0, 0]);
        // Add some opaque pixels
        for i in 0..4 {
            let idx = (i * 8 + i) * 4;
            pixels[idx] = 255;
            pixels[idx + 3] = 255;
        }
        let ctx = EffectContext::new(8, 8);
        let params = make_shadow_params();
        let baseline = apply_drop_shadow(&pixels, &ctx, &params);
        for i in 0..10 {
            let result = apply_drop_shadow(&pixels, &ctx, &params);
            assert_eq!(result, baseline, "run {i} differs");
        }
    }

    // ------------------------------------------------------------------
    // Edge cases
    // ------------------------------------------------------------------

    #[test]
    fn drop_shadow_empty_pixels() {
        let ctx = EffectContext::new(0, 0);
        let result = apply_drop_shadow(&[], &ctx, &make_shadow_params());
        assert!(result.is_empty());
    }

    #[test]
    fn drop_shadow_undersized_pixels() {
        let ctx = EffectContext::new(10, 10);
        let result = apply_drop_shadow(&[0u8; 8], &ctx, &make_shadow_params());
        assert_eq!(result, [0u8; 8]);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("shadow.rs");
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
                "shadow.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("shadow.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "shadow.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_shadow_module() {
        let source = include_str!("shadow.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "shadow.rs must not contain unsafe in production code"
        );
    }
}
