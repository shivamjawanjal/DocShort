//! Opacity effect.
//!
//! Multiplies each pixel's alpha channel by the given factor.
//! RGB channels are unchanged.

use crate::context::EffectContext;
use crate::effect::OpacityParams;

/// Multiplies each pixel's alpha by `params.factor`.
///
/// RGB channels are preserved unchanged. Alpha is clamped
/// to `[0, 255]`.
pub fn apply_opacity(pixels: &[u8], ctx: &EffectContext, params: &OpacityParams) -> Vec<u8> {
    let total = ctx.byte_len();
    if total == 0 || pixels.len() < total {
        return pixels.to_vec();
    }
    let factor = params.factor.clamp(0.0, 1.0);
    let mut result = Vec::with_capacity(total);
    for chunk in pixels.chunks_exact(4) {
        result.push(chunk[0]);
        result.push(chunk[1]);
        result.push(chunk[2]);
        result.push((chunk[3] as f64 * factor).round().clamp(0.0, 255.0) as u8);
    }
    result
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::effect::OpacityParams;

    fn solid_frame(w: u32, h: u32, color: [u8; 4]) -> Vec<u8> {
        let mut pixels = vec![0u8; (w * h * 4) as usize];
        for chunk in pixels.chunks_exact_mut(4) {
            chunk.copy_from_slice(&color);
        }
        pixels
    }

    // ------------------------------------------------------------------
    // Basic tests
    // ------------------------------------------------------------------

    #[test]
    fn opacity_identity() {
        let pixels = solid_frame(5, 5, [128, 64, 32, 200]);
        let ctx = EffectContext::new(5, 5);
        let result = apply_opacity(&pixels, &ctx, &OpacityParams { factor: 1.0 });
        assert_eq!(result, pixels);
    }

    #[test]
    fn opacity_zero_transparent() {
        let pixels = solid_frame(2, 2, [100, 100, 100, 200]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_opacity(&pixels, &ctx, &OpacityParams { factor: 0.0 });
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[3], 0);
            assert_eq!(chunk[0], 100); // RGB unchanged
        }
    }

    #[test]
    fn opacity_half() {
        let pixels = solid_frame(2, 2, [100, 100, 100, 200]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_opacity(&pixels, &ctx, &OpacityParams { factor: 0.5 });
        for chunk in result.chunks_exact(4) {
            // 200 * 0.5 = 100
            assert_eq!(chunk[3], 100);
        }
    }

    #[test]
    fn opacity_preserves_rgb() {
        let pixels = solid_frame(2, 2, [255, 128, 64, 200]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_opacity(&pixels, &ctx, &OpacityParams { factor: 0.3 });
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], 255);
            assert_eq!(chunk[1], 128);
            assert_eq!(chunk[2], 64);
        }
    }

    #[test]
    fn opacity_clamps_above_one() {
        let pixels = solid_frame(2, 2, [100, 100, 100, 200]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_opacity(&pixels, &ctx, &OpacityParams { factor: 2.0 });
        // Factor is clamped to 1.0, so alpha = 200 * 1.0 = 200
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[3], 200);
        }
    }

    #[test]
    fn opacity_clamps_below_zero() {
        let pixels = solid_frame(2, 2, [100, 100, 100, 100]);
        let ctx = EffectContext::new(2, 2);
        let result = apply_opacity(&pixels, &ctx, &OpacityParams { factor: -1.0 });
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[3], 0);
        }
    }

    // ------------------------------------------------------------------
    // Determinism tests
    // ------------------------------------------------------------------

    #[test]
    fn opacity_deterministic() {
        let pixels = solid_frame(10, 10, [128, 64, 32, 200]);
        let ctx = EffectContext::new(10, 10);
        let params = OpacityParams { factor: 0.75 };
        let r1 = apply_opacity(&pixels, &ctx, &params);
        let r2 = apply_opacity(&pixels, &ctx, &params);
        assert_eq!(r1, r2);
    }

    #[test]
    fn opacity_10_runs_identical() {
        let pixels = solid_frame(8, 8, [128, 100, 80, 200]);
        let ctx = EffectContext::new(8, 8);
        let params = OpacityParams { factor: 0.6 };
        let baseline = apply_opacity(&pixels, &ctx, &params);
        for i in 0..10 {
            assert_eq!(apply_opacity(&pixels, &ctx, &params), baseline, "run {i}");
        }
    }

    // ------------------------------------------------------------------
    // Edge cases
    // ------------------------------------------------------------------

    #[test]
    fn opacity_empty() {
        let ctx = EffectContext::new(0, 0);
        let result = apply_opacity(&[], &ctx, &OpacityParams { factor: 0.5 });
        assert!(result.is_empty());
    }

    #[test]
    fn opacity_undersized() {
        let ctx = EffectContext::new(10, 10);
        let result = apply_opacity(&[0u8; 8], &ctx, &OpacityParams { factor: 0.5 });
        assert_eq!(result, [0u8; 8]);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("opacity.rs");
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
                "opacity.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("opacity.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "opacity.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_opacity_module() {
        let source = include_str!("opacity.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "opacity.rs must not contain unsafe in production code"
        );
    }
}
