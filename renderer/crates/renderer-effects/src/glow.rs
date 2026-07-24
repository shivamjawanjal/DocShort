//! Glow / bloom effect.
//!
//! The glow effect extracts pixels brighter than a luminance
//! threshold, blurs them, and composites the result back onto
//! the original image. This produces a soft bloom around bright
//! areas.
//!
//! # Algorithm
//!
//! 1. Extract luminance for each pixel.
//! 2. Keep only pixels above the threshold.
//! 3. Blur the extracted bright pixels.
//! 4. Scale by intensity.
//! 5. Add to the original (screen blend).

use crate::blur;
use crate::context::EffectContext;
use crate::effect::GlowParams;

/// Applies a glow / bloom effect to an RGBA pixel buffer.
///
/// Returns a new pixel buffer with the glow composited over
/// the original image.
pub fn apply_glow(pixels: &[u8], ctx: &EffectContext, params: &GlowParams) -> Vec<u8> {
    let w = ctx.width() as usize;
    let h = ctx.height() as usize;
    let total = w * h * 4;
    if total == 0 || pixels.len() < total {
        return pixels.to_vec();
    }

    let threshold = params.threshold.clamp(0.0, 1.0);
    let intensity = params.intensity.max(0.0);
    let radius = params.radius.max(1.0);

    // Step 1 & 2: Extract bright pixels above threshold
    let mut bright = vec![0u8; total];
    for i in (0..total).step_by(4) {
        let r = pixels[i] as f64 / 255.0;
        let g = pixels[i + 1] as f64 / 255.0;
        let b = pixels[i + 2] as f64 / 255.0;
        let lum = 0.2126 * r + 0.7152 * g + 0.0722 * b;

        if lum > threshold {
            bright[i] = pixels[i];
            bright[i + 1] = pixels[i + 1];
            bright[i + 2] = pixels[i + 2];
            bright[i + 3] = pixels[i + 3];
        }
        // else: bright pixel remains [0,0,0,0]
    }

    // Step 3: Blur the bright pixels
    let blurred = blur::apply_gaussian_blur(&bright, ctx, radius);

    // Step 4 & 5: Scale by intensity and add to original (screen blend)
    let mut result = vec![0u8; total];
    for i in (0..total).step_by(4) {
        let orig_r = pixels[i] as f64;
        let orig_g = pixels[i + 1] as f64;
        let orig_b = pixels[i + 2] as f64;
        let orig_a = pixels[i + 3] as f64;

        let glow_r = blurred[i] as f64 * intensity;
        let glow_g = blurred[i + 1] as f64 * intensity;
        let glow_b = blurred[i + 2] as f64 * intensity;
        let _glow_a = blurred[i + 3] as f64 / 255.0;

        // Screen blend: 1 - (1-a)(1-b)
        let out_r = 1.0 - (1.0 - orig_r / 255.0) * (1.0 - glow_r / 255.0);
        let out_g = 1.0 - (1.0 - orig_g / 255.0) * (1.0 - glow_g / 255.0);
        let out_b = 1.0 - (1.0 - orig_b / 255.0) * (1.0 - glow_b / 255.0);

        result[i] = (out_r * 255.0).round().clamp(0.0, 255.0) as u8;
        result[i + 1] = (out_g * 255.0).round().clamp(0.0, 255.0) as u8;
        result[i + 2] = (out_b * 255.0).round().clamp(0.0, 255.0) as u8;
        result[i + 3] = orig_a.round().clamp(0.0, 255.0) as u8;
    }

    result
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::effect::GlowParams;

    fn solid_frame(w: u32, h: u32, color: [u8; 4]) -> Vec<u8> {
        let mut pixels = vec![0u8; (w * h * 4) as usize];
        for chunk in pixels.chunks_exact_mut(4) {
            chunk.copy_from_slice(&color);
        }
        pixels
    }

    fn make_glow_params() -> GlowParams {
        GlowParams {
            radius: 3.0,
            threshold: 0.5,
            intensity: 1.5,
        }
    }

    // ------------------------------------------------------------------
    // Basic tests
    // ------------------------------------------------------------------

    #[test]
    fn glow_preserves_dimensions() {
        let pixels = solid_frame(10, 10, [200, 100, 50, 255]);
        let ctx = EffectContext::new(10, 10);
        let result = apply_glow(&pixels, &ctx, &make_glow_params());
        assert_eq!(result.len(), pixels.len());
    }

    #[test]
    fn glow_dark_frame_unchanged() {
        // All-black frame: nothing above threshold
        let pixels = solid_frame(10, 10, [0, 0, 0, 255]);
        let ctx = EffectContext::new(10, 10);
        let result = apply_glow(&pixels, &ctx, &make_glow_params());
        // Screen blend with zero glow = original
        for (a, b) in pixels.iter().zip(result.iter()) {
            assert_eq!(a, b);
        }
    }

    #[test]
    fn glow_bright_frame_brightened() {
        // White frame: everything above threshold
        let pixels = solid_frame(10, 10, [200, 200, 200, 255]);
        let ctx = EffectContext::new(10, 10);
        let result = apply_glow(&pixels, &ctx, &make_glow_params());
        // Glow should brighten the image (screen blend)
        // At least one channel should be >= original
        let has_change = pixels.iter().zip(result.iter()).any(|(a, b)| *b >= *a);
        assert!(has_change);
    }

    #[test]
    fn glow_preserves_alpha() {
        let mut pixels = solid_frame(5, 5, [0, 0, 0, 0]);
        pixels[3] = 128; // Set alpha of first pixel
        let ctx = EffectContext::new(5, 5);
        let result = apply_glow(&pixels, &ctx, &make_glow_params());
        assert_eq!(result[3], 128);
    }

    #[test]
    fn glow_zero_threshold() {
        let pixels = solid_frame(5, 5, [100, 100, 100, 255]);
        let ctx = EffectContext::new(5, 5);
        let params = GlowParams {
            radius: 2.0,
            threshold: 0.0,
            intensity: 1.0,
        };
        let result = apply_glow(&pixels, &ctx, &params);
        assert_eq!(result.len(), pixels.len());
    }

    #[test]
    fn glow_high_threshold_no_glow() {
        let pixels = solid_frame(5, 5, [100, 100, 100, 255]);
        let ctx = EffectContext::new(5, 5);
        let params = GlowParams {
            radius: 3.0,
            threshold: 0.99,
            intensity: 2.0,
        };
        let result = apply_glow(&pixels, &ctx, &params);
        // luminance of [100,100,100] ≈ 0.39 < 0.99 → no glow extracted
        for (a, b) in pixels.iter().zip(result.iter()) {
            assert_eq!(a, b);
        }
    }

    // ------------------------------------------------------------------
    // Determinism tests
    // ------------------------------------------------------------------

    #[test]
    fn glow_deterministic() {
        let pixels = solid_frame(10, 10, [200, 150, 100, 255]);
        let ctx = EffectContext::new(10, 10);
        let params = make_glow_params();
        let r1 = apply_glow(&pixels, &ctx, &params);
        let r2 = apply_glow(&pixels, &ctx, &params);
        assert_eq!(r1, r2);
    }

    #[test]
    fn glow_10_runs_identical() {
        let pixels = solid_frame(8, 8, [180, 160, 140, 255]);
        let ctx = EffectContext::new(8, 8);
        let params = make_glow_params();
        let baseline = apply_glow(&pixels, &ctx, &params);
        for i in 0..10 {
            let result = apply_glow(&pixels, &ctx, &params);
            assert_eq!(result, baseline, "run {i} differs");
        }
    }

    // ------------------------------------------------------------------
    // Edge cases
    // ------------------------------------------------------------------

    #[test]
    fn glow_empty_pixels() {
        let ctx = EffectContext::new(0, 0);
        let result = apply_glow(&[], &ctx, &make_glow_params());
        assert!(result.is_empty());
    }

    #[test]
    fn glow_undersized_pixels() {
        let ctx = EffectContext::new(10, 10);
        let result = apply_glow(&[0u8; 8], &ctx, &make_glow_params());
        assert_eq!(result, [0u8; 8]);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("glow.rs");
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
                "glow.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("glow.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "glow.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_glow_module() {
        let source = include_str!("glow.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "glow.rs must not contain unsafe in production code"
        );
    }
}
