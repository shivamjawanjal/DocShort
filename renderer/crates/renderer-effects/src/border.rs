//! Border effect.
//!
//! Draws a solid-color border around the frame. The border
//! reduces the visible content area by the specified thickness
//! on each side. The output dimensions match the input.

use crate::context::EffectContext;
use crate::effect::BorderParams;

/// Applies a solid-color border to an RGBA pixel buffer.
///
/// The border is drawn on the edges of the frame. The content
/// pixels inside the border are preserved unchanged.
pub fn apply_border(pixels: &[u8], ctx: &EffectContext, params: &BorderParams) -> Vec<u8> {
    let w = ctx.width() as usize;
    let h = ctx.height() as usize;
    let total = w * h * 4;
    if total == 0 || pixels.len() < total {
        return pixels.to_vec();
    }

    let thickness = params.thickness as usize;
    let color = params.color;
    let mut result = pixels.to_vec();

    // Top border
    for y in 0..thickness.min(h) {
        for x in 0..w {
            let idx = (y * w + x) * 4;
            result[idx] = color[0];
            result[idx + 1] = color[1];
            result[idx + 2] = color[2];
            result[idx + 3] = color[3];
        }
    }

    // Bottom border
    let bottom_start = h.saturating_sub(thickness);
    for y in bottom_start..h {
        for x in 0..w {
            let idx = (y * w + x) * 4;
            result[idx] = color[0];
            result[idx + 1] = color[1];
            result[idx + 2] = color[2];
            result[idx + 3] = color[3];
        }
    }

    // Left border (between top and bottom borders)
    for y in thickness.min(h)..bottom_start {
        for x in 0..thickness.min(w) {
            let idx = (y * w + x) * 4;
            result[idx] = color[0];
            result[idx + 1] = color[1];
            result[idx + 2] = color[2];
            result[idx + 3] = color[3];
        }
    }

    // Right border (between top and bottom borders)
    let right_start = w.saturating_sub(thickness);
    for y in thickness.min(h)..bottom_start {
        for x in right_start..w {
            let idx = (y * w + x) * 4;
            result[idx] = color[0];
            result[idx + 1] = color[1];
            result[idx + 2] = color[2];
            result[idx + 3] = color[3];
        }
    }

    result
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::effect::BorderParams;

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
    fn border_preserves_dimensions() {
        let pixels = solid_frame(10, 10, [100, 100, 100, 255]);
        let ctx = EffectContext::new(10, 10);
        let result = apply_border(
            &pixels,
            &ctx,
            &BorderParams {
                thickness: 2,
                color: [0, 0, 0, 255],
            },
        );
        assert_eq!(result.len(), pixels.len());
    }

    #[test]
    fn border_top_row_is_border_color() {
        let pixels = solid_frame(10, 10, [100, 100, 100, 255]);
        let ctx = EffectContext::new(10, 10);
        let result = apply_border(
            &pixels,
            &ctx,
            &BorderParams {
                thickness: 2,
                color: [0, 0, 0, 255],
            },
        );
        // Top 2 rows should be border color
        for x in 0..10 {
            let idx = x * 4;
            assert_eq!(result[idx], 0);
            assert_eq!(result[idx + 1], 0);
            assert_eq!(result[idx + 2], 0);
            assert_eq!(result[idx + 3], 255);
        }
    }

    #[test]
    fn border_bottom_row_is_border_color() {
        let pixels = solid_frame(10, 10, [100, 100, 100, 255]);
        let ctx = EffectContext::new(10, 10);
        let result = apply_border(
            &pixels,
            &ctx,
            &BorderParams {
                thickness: 2,
                color: [255, 0, 0, 255],
            },
        );
        // Bottom 2 rows should be border color
        for x in 0..10 {
            let idx = (9 * 10 + x) * 4;
            assert_eq!(result[idx], 255);
        }
    }

    #[test]
    fn border_left_column_is_border_color() {
        let pixels = solid_frame(10, 10, [100, 100, 100, 255]);
        let ctx = EffectContext::new(10, 10);
        let result = apply_border(
            &pixels,
            &ctx,
            &BorderParams {
                thickness: 3,
                color: [0, 255, 0, 255],
            },
        );
        // Left 3 columns in middle rows should be border color
        for y in 3..7 {
            let idx = (y * 10) * 4;
            assert_eq!(result[idx + 1], 255); // G
        }
    }

    #[test]
    fn border_center_preserved() {
        let pixels = solid_frame(10, 10, [100, 100, 100, 255]);
        let ctx = EffectContext::new(10, 10);
        let result = apply_border(
            &pixels,
            &ctx,
            &BorderParams {
                thickness: 2,
                color: [0, 0, 0, 255],
            },
        );
        // Center pixel (5,5) should be unchanged
        let idx = (5 * 10 + 5) * 4;
        assert_eq!(result[idx], 100);
        assert_eq!(result[idx + 1], 100);
        assert_eq!(result[idx + 2], 100);
    }

    #[test]
    fn border_zero_thickness() {
        let pixels = solid_frame(10, 10, [100, 100, 100, 255]);
        let ctx = EffectContext::new(10, 10);
        let result = apply_border(
            &pixels,
            &ctx,
            &BorderParams {
                thickness: 0,
                color: [0, 0, 0, 255],
            },
        );
        assert_eq!(result, pixels);
    }

    #[test]
    fn border_full_frame() {
        let pixels = solid_frame(5, 5, [100, 100, 100, 255]);
        let ctx = EffectContext::new(5, 5);
        let result = apply_border(
            &pixels,
            &ctx,
            &BorderParams {
                thickness: 100,
                color: [0, 0, 0, 255],
            },
        );
        // Border thickness > frame: entire frame is border
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], 0);
            assert_eq!(chunk[3], 255);
        }
    }

    // ------------------------------------------------------------------
    // Determinism tests
    // ------------------------------------------------------------------

    #[test]
    fn border_deterministic() {
        let pixels = solid_frame(10, 10, [100, 100, 100, 255]);
        let ctx = EffectContext::new(10, 10);
        let params = BorderParams {
            thickness: 3,
            color: [50, 100, 150, 200],
        };
        let r1 = apply_border(&pixels, &ctx, &params);
        let r2 = apply_border(&pixels, &ctx, &params);
        assert_eq!(r1, r2);
    }

    #[test]
    fn border_10_runs_identical() {
        let pixels = solid_frame(8, 8, [128, 100, 80, 200]);
        let ctx = EffectContext::new(8, 8);
        let params = BorderParams {
            thickness: 2,
            color: [0, 0, 0, 255],
        };
        let baseline = apply_border(&pixels, &ctx, &params);
        for i in 0..10 {
            assert_eq!(apply_border(&pixels, &ctx, &params), baseline, "run {i}");
        }
    }

    // ------------------------------------------------------------------
    // Edge cases
    // ------------------------------------------------------------------

    #[test]
    fn border_empty() {
        let ctx = EffectContext::new(0, 0);
        let result = apply_border(
            &[],
            &ctx,
            &BorderParams {
                thickness: 5,
                color: [0, 0, 0, 255],
            },
        );
        assert!(result.is_empty());
    }

    #[test]
    fn border_undersized() {
        let ctx = EffectContext::new(10, 10);
        let result = apply_border(
            &[0u8; 8],
            &ctx,
            &BorderParams {
                thickness: 2,
                color: [0, 0, 0, 255],
            },
        );
        assert_eq!(result, [0u8; 8]);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("border.rs");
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
                "border.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("border.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "border.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_border_module() {
        let source = include_str!("border.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "border.rs must not contain unsafe in production code"
        );
    }
}
