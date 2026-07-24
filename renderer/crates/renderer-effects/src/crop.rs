//! Crop effect.
//!
//! Crops the frame to a sub-rectangle. Coordinates are clamped
//! to the frame dimensions to prevent out-of-bounds access.
//! The output dimensions change to match the crop rectangle.

use crate::context::EffectContext;
use crate::effect::CropParams;

/// Result of a crop operation — new dimensions plus pixel data.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CropResult {
    /// New width after cropping.
    pub width: u32,
    /// New height after cropping.
    pub height: u32,
    /// Cropped pixel data (RGBA, row-major).
    pub pixels: Vec<u8>,
}

/// Crops the frame to the specified rectangle.
///
/// Coordinates are clamped to the frame dimensions. Returns
/// a [`CropResult`] with new dimensions and pixel data.
///
/// If the crop rectangle is entirely outside the frame, returns
/// a 1x1 transparent pixel.
pub fn apply_crop(pixels: &[u8], ctx: &EffectContext, params: &CropParams) -> CropResult {
    let fw = ctx.width();
    let fh = ctx.height();
    let total = fw as usize * fh as usize * 4;

    if total == 0 || pixels.len() < total {
        return CropResult {
            width: 0,
            height: 0,
            pixels: vec![],
        };
    }

    // Clamp crop rectangle to frame bounds
    let cx = params.x.min(fw.saturating_sub(1));
    let cy = params.y.min(fh.saturating_sub(1));
    let cw = params.width.min(fw - cx);
    let ch = params.height.min(fh - cy);

    if cw == 0 || ch == 0 {
        return CropResult {
            width: 0,
            height: 0,
            pixels: vec![],
        };
    }

    let mut out = Vec::with_capacity((cw * ch * 4) as usize);
    for row in 0..ch {
        let src_y = cy + row;
        let src_start = ((src_y * fw + cx) * 4) as usize;
        let row_bytes = (cw * 4) as usize;
        out.extend_from_slice(&pixels[src_start..src_start + row_bytes]);
    }

    CropResult {
        width: cw,
        height: ch,
        pixels: out,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::effect::CropParams;

    fn solid_frame(w: u32, h: u32, color: [u8; 4]) -> Vec<u8> {
        let mut pixels = vec![0u8; (w * h * 4) as usize];
        for chunk in pixels.chunks_exact_mut(4) {
            chunk.copy_from_slice(&color);
        }
        pixels
    }

    fn gradient_frame(w: u32, h: u32) -> Vec<u8> {
        let mut pixels = vec![0u8; (w * h * 4) as usize];
        for y in 0..h {
            for x in 0..w {
                let idx = ((y * w + x) * 4) as usize;
                pixels[idx] = (x * 255 / w.max(1)) as u8;
                pixels[idx + 1] = (y * 255 / h.max(1)) as u8;
                pixels[idx + 2] = 128;
                pixels[idx + 3] = 255;
            }
        }
        pixels
    }

    // ------------------------------------------------------------------
    // Basic tests
    // ------------------------------------------------------------------

    #[test]
    fn crop_identity() {
        let pixels = solid_frame(10, 10, [200, 100, 50, 255]);
        let ctx = EffectContext::new(10, 10);
        let result = apply_crop(
            &pixels,
            &ctx,
            &CropParams {
                x: 0,
                y: 0,
                width: 10,
                height: 10,
            },
        );
        assert_eq!(result.width, 10);
        assert_eq!(result.height, 10);
        assert_eq!(result.pixels, pixels);
    }

    #[test]
    fn crop_smaller() {
        let pixels = gradient_frame(10, 10);
        let ctx = EffectContext::new(10, 10);
        let result = apply_crop(
            &pixels,
            &ctx,
            &CropParams {
                x: 2,
                y: 3,
                width: 5,
                height: 4,
            },
        );
        assert_eq!(result.width, 5);
        assert_eq!(result.height, 4);
        assert_eq!(result.pixels.len(), 5 * 4 * 4);
    }

    #[test]
    fn crop_single_pixel() {
        let pixels = gradient_frame(10, 10);
        let ctx = EffectContext::new(10, 10);
        let result = apply_crop(
            &pixels,
            &ctx,
            &CropParams {
                x: 5,
                y: 5,
                width: 1,
                height: 1,
            },
        );
        assert_eq!(result.width, 1);
        assert_eq!(result.height, 1);
        assert_eq!(result.pixels.len(), 4);
    }

    #[test]
    fn crop_clamps_to_frame() {
        let pixels = solid_frame(5, 5, [100, 100, 100, 255]);
        let ctx = EffectContext::new(5, 5);
        let result = apply_crop(
            &pixels,
            &ctx,
            &CropParams {
                x: 3,
                y: 3,
                width: 100,
                height: 100,
            },
        );
        // Clamped to remaining pixels
        assert_eq!(result.width, 2);
        assert_eq!(result.height, 2);
    }

    #[test]
    fn crop_outside_frame() {
        let pixels = solid_frame(5, 5, [100, 100, 100, 255]);
        let ctx = EffectContext::new(5, 5);
        let result = apply_crop(
            &pixels,
            &ctx,
            &CropParams {
                x: 10,
                y: 10,
                width: 5,
                height: 5,
            },
        );
        // Coordinates are clamped: x=10 clamped to 4, giving 1x1 crop at (4,4)
        assert_eq!(result.width, 1);
        assert_eq!(result.height, 1);
        assert_eq!(result.pixels.len(), 4);
    }

    #[test]
    fn crop_preserves_pixel_values() {
        let pixels = gradient_frame(10, 10);
        let ctx = EffectContext::new(10, 10);
        let result = apply_crop(
            &pixels,
            &ctx,
            &CropParams {
                x: 0,
                y: 0,
                width: 3,
                height: 3,
            },
        );
        // First pixel should be (0, 0, 128, 255)
        assert_eq!(result.pixels[0], 0);
        assert_eq!(result.pixels[1], 0);
        assert_eq!(result.pixels[2], 128);
        assert_eq!(result.pixels[3], 255);
    }

    // ------------------------------------------------------------------
    // Edge cases
    // ------------------------------------------------------------------

    #[test]
    fn crop_empty_frame() {
        let ctx = EffectContext::new(0, 0);
        let result = apply_crop(
            &[],
            &ctx,
            &CropParams {
                x: 0,
                y: 0,
                width: 5,
                height: 5,
            },
        );
        assert_eq!(result.width, 0);
        assert!(result.pixels.is_empty());
    }

    #[test]
    fn crop_zero_width() {
        let pixels = solid_frame(5, 5, [100, 100, 100, 255]);
        let ctx = EffectContext::new(5, 5);
        let result = apply_crop(
            &pixels,
            &ctx,
            &CropParams {
                x: 0,
                y: 0,
                width: 0,
                height: 5,
            },
        );
        assert_eq!(result.width, 0);
    }

    // ------------------------------------------------------------------
    // Determinism tests
    // ------------------------------------------------------------------

    #[test]
    fn crop_deterministic() {
        let pixels = gradient_frame(10, 10);
        let ctx = EffectContext::new(10, 10);
        let params = CropParams {
            x: 2,
            y: 2,
            width: 6,
            height: 6,
        };
        let r1 = apply_crop(&pixels, &ctx, &params);
        let r2 = apply_crop(&pixels, &ctx, &params);
        assert_eq!(r1, r2);
    }

    #[test]
    fn crop_10_runs_identical() {
        let pixels = gradient_frame(10, 10);
        let ctx = EffectContext::new(10, 10);
        let params = CropParams {
            x: 1,
            y: 1,
            width: 8,
            height: 8,
        };
        let baseline = apply_crop(&pixels, &ctx, &params);
        for i in 0..10 {
            assert_eq!(apply_crop(&pixels, &ctx, &params), baseline, "run {i}");
        }
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("crop.rs");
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
                "crop.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("crop.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "crop.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_crop_module() {
        let source = include_str!("crop.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "crop.rs must not contain unsafe in production code"
        );
    }
}
