//! Gaussian and box blur effects.
//!
//! Blur operations are performed as separable two-pass filters:
//! first a horizontal pass, then a vertical pass. This reduces
//! the per-pixel cost from O(r²) to O(r).
//!
//! # Determinism
//!
//! Both blur types use integer-indexed kernels with `f64`
//! arithmetic and `round().clamp()` for `u8` output. Given
//! identical input frames and parameters, the output is
//! byte-identical across runs.

use crate::context::EffectContext;

/// Applies a Gaussian blur to an RGBA pixel buffer.
///
/// Uses a separable two-pass approach with a binomial-weighted
/// kernel. The kernel is precomputed for the given radius.
///
/// # Arguments
///
/// * `pixels` — RGBA pixel data (4 bytes per pixel, row-major)
/// * `ctx` — Frame context with dimensions
/// * `radius` — Blur radius (must be >= 1.0)
///
/// # Panics
///
/// Does not panic. Radius is clamped to >= 1.0.
pub fn apply_gaussian_blur(pixels: &[u8], ctx: &EffectContext, radius: f64) -> Vec<u8> {
    let radius = radius.max(1.0);
    let kernel = gaussian_kernel(radius);
    apply_separable_blur(pixels, ctx, &kernel)
}

/// Applies a box blur to an RGBA pixel buffer.
///
/// Uses a separable two-pass approach with a uniform-weighted
/// kernel.
///
/// # Arguments
///
/// * `pixels` — RGBA pixel data (4 bytes per pixel, row-major)
/// * `ctx` — Frame context with dimensions
/// * `radius` — Blur radius (must be >= 1.0)
pub fn apply_box_blur(pixels: &[u8], ctx: &EffectContext, radius: f64) -> Vec<u8> {
    let radius = radius.max(1.0);
    let kernel = box_kernel(radius);
    apply_separable_blur(pixels, ctx, &kernel)
}

/// Precomputes a Gaussian (binomial approximation) kernel.
///
/// The kernel is normalized so that the weights sum to 1.0.
fn gaussian_kernel(radius: f64) -> Vec<f64> {
    let r = radius.ceil() as i32;
    let size = (2 * r + 1) as usize;
    let sigma = radius / 3.0;
    let sigma2 = sigma * sigma;
    let mut kernel = Vec::with_capacity(size);
    let mut sum = 0.0;
    for i in 0..size {
        let x = (i as f64) - (r as f64);
        let w = (-x * x / (2.0 * sigma2)).exp();
        kernel.push(w);
        sum += w;
    }
    // Normalize
    for w in &mut kernel {
        *w /= sum;
    }
    kernel
}

/// Precomputes a box (uniform) kernel.
fn box_kernel(radius: f64) -> Vec<f64> {
    let r = radius.ceil() as i32;
    let size = (2 * r + 1) as usize;
    let weight = 1.0 / size as f64;
    vec![weight; size]
}

/// Separable two-pass blur (horizontal then vertical).
fn apply_separable_blur(pixels: &[u8], ctx: &EffectContext, kernel: &[f64]) -> Vec<u8> {
    let w = ctx.width() as usize;
    let h = ctx.height() as usize;
    let total = w * h * 4;
    if total == 0 || pixels.len() < total {
        return pixels.to_vec();
    }

    let k_radius = (kernel.len() / 2) as i32;

    // Horizontal pass: read from `pixels`, write to `tmp`
    let mut tmp = vec![0u8; total];
    for y in 0..h {
        for x in 0..w {
            let dst_idx = (y * w + x) * 4;
            let mut r_acc = 0.0;
            let mut g_acc = 0.0;
            let mut b_acc = 0.0;
            let mut a_acc = 0.0;

            for (ki, &kw) in kernel.iter().enumerate() {
                let sx = (x as i32) + (ki as i32) - k_radius;
                let sx = sx.clamp(0, (w - 1) as i32) as usize;
                let src_idx = (y * w + sx) * 4;
                r_acc += pixels[src_idx] as f64 * kw;
                g_acc += pixels[src_idx + 1] as f64 * kw;
                b_acc += pixels[src_idx + 2] as f64 * kw;
                a_acc += pixels[src_idx + 3] as f64 * kw;
            }

            tmp[dst_idx] = r_acc.round().clamp(0.0, 255.0) as u8;
            tmp[dst_idx + 1] = g_acc.round().clamp(0.0, 255.0) as u8;
            tmp[dst_idx + 2] = b_acc.round().clamp(0.0, 255.0) as u8;
            tmp[dst_idx + 3] = a_acc.round().clamp(0.0, 255.0) as u8;
        }
    }

    // Vertical pass: read from `tmp`, write to `output`
    let mut output = vec![0u8; total];
    for y in 0..h {
        for x in 0..w {
            let dst_idx = (y * w + x) * 4;
            let mut r_acc = 0.0;
            let mut g_acc = 0.0;
            let mut b_acc = 0.0;
            let mut a_acc = 0.0;

            for (ki, &kw) in kernel.iter().enumerate() {
                let sy = (y as i32) + (ki as i32) - k_radius;
                let sy = sy.clamp(0, (h - 1) as i32) as usize;
                let src_idx = (sy * w + x) * 4;
                r_acc += tmp[src_idx] as f64 * kw;
                g_acc += tmp[src_idx + 1] as f64 * kw;
                b_acc += tmp[src_idx + 2] as f64 * kw;
                a_acc += tmp[src_idx + 3] as f64 * kw;
            }

            output[dst_idx] = r_acc.round().clamp(0.0, 255.0) as u8;
            output[dst_idx + 1] = g_acc.round().clamp(0.0, 255.0) as u8;
            output[dst_idx + 2] = b_acc.round().clamp(0.0, 255.0) as u8;
            output[dst_idx + 3] = a_acc.round().clamp(0.0, 255.0) as u8;
        }
    }

    output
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

    fn gradient_frame(w: u32, h: u32) -> Vec<u8> {
        let mut pixels = vec![0u8; (w * h * 4) as usize];
        for y in 0..h {
            for x in 0..w {
                let idx = ((y * w + x) * 4) as usize;
                let val = ((x + y) * 127 / (w + h).max(1)) as u8;
                pixels[idx] = val;
                pixels[idx + 1] = val;
                pixels[idx + 2] = val;
                pixels[idx + 3] = 255;
            }
        }
        pixels
    }

    // ------------------------------------------------------------------
    // Gaussian kernel tests
    // ------------------------------------------------------------------

    #[test]
    fn gaussian_kernel_size() {
        let k = gaussian_kernel(3.0);
        // ceil(3.0) = 3, kernel size = 2*3+1 = 7
        assert_eq!(k.len(), 7);
    }

    #[test]
    fn gaussian_kernel_normalization() {
        let k = gaussian_kernel(5.0);
        let sum: f64 = k.iter().sum();
        assert!((sum - 1.0).abs() < 1e-10, "kernel sum = {sum}");
    }

    #[test]
    fn gaussian_kernel_symmetry() {
        let k = gaussian_kernel(4.0);
        let len = k.len();
        for i in 0..len / 2 {
            assert!(
                (k[i] - k[len - 1 - i]).abs() < 1e-10,
                "kernel not symmetric at {i}"
            );
        }
    }

    #[test]
    fn gaussian_kernel_center_is_largest() {
        let k = gaussian_kernel(3.0);
        let center = k.len() / 2;
        for (i, &w) in k.iter().enumerate() {
            if i != center {
                assert!(k[center] > w, "center not largest at {i}");
            }
        }
    }

    // ------------------------------------------------------------------
    // Box kernel tests
    // ------------------------------------------------------------------

    #[test]
    fn box_kernel_uniform() {
        let k = box_kernel(2.0);
        let expected = 1.0 / k.len() as f64;
        for &w in &k {
            assert!((w - expected).abs() < 1e-10);
        }
    }

    #[test]
    fn box_kernel_size() {
        let k = box_kernel(3.0);
        assert_eq!(k.len(), 7);
    }

    // ------------------------------------------------------------------
    // Gaussian blur tests
    // ------------------------------------------------------------------

    #[test]
    fn gaussian_blur_identity_1x1() {
        let pixels = solid_frame(1, 1, [128, 128, 128, 255]);
        let ctx = EffectContext::new(1, 1);
        let result = apply_gaussian_blur(&pixels, &ctx, 1.0);
        // Single pixel can't be blurred — should stay close
        assert_eq!(result.len(), 4);
        // Alpha preserved
        assert_eq!(result[3], 255);
    }

    #[test]
    fn gaussian_blur_preserves_dimensions() {
        let pixels = solid_frame(10, 10, [200, 100, 50, 255]);
        let ctx = EffectContext::new(10, 10);
        let result = apply_gaussian_blur(&pixels, &ctx, 2.0);
        assert_eq!(result.len(), pixels.len());
    }

    #[test]
    fn gaussian_blur_solid_frame_unchanged() {
        let pixels = solid_frame(10, 10, [128, 128, 128, 255]);
        let ctx = EffectContext::new(10, 10);
        let result = apply_gaussian_blur(&pixels, &ctx, 5.0);
        // Solid frame blurred should remain solid
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], 128);
            assert_eq!(chunk[1], 128);
            assert_eq!(chunk[2], 128);
            assert_eq!(chunk[3], 255);
        }
    }

    #[test]
    fn gaussian_blur_reduces_gradient_range() {
        let pixels = gradient_frame(20, 20);
        let ctx = EffectContext::new(20, 20);
        let result = apply_gaussian_blur(&pixels, &ctx, 5.0);
        // Blurred gradient should have smaller min/max range
        let orig_min = pixels.iter().step_by(4).copied().min().unwrap_or(0);
        let orig_max = pixels.iter().step_by(4).copied().max().unwrap_or(0);
        let res_min = result.iter().step_by(4).copied().min().unwrap_or(0);
        let res_max = result.iter().step_by(4).copied().max().unwrap_or(0);
        assert!(res_max - res_min <= orig_max - orig_min);
    }

    #[test]
    fn gaussian_blur_clamps_negative_radius() {
        let pixels = solid_frame(5, 5, [100, 100, 100, 255]);
        let ctx = EffectContext::new(5, 5);
        let result = apply_gaussian_blur(&pixels, &ctx, -1.0);
        assert_eq!(result.len(), pixels.len());
    }

    #[test]
    fn gaussian_blur_zero_radius() {
        let pixels = solid_frame(5, 5, [100, 100, 100, 255]);
        let ctx = EffectContext::new(5, 5);
        let result = apply_gaussian_blur(&pixels, &ctx, 0.0);
        assert_eq!(result.len(), pixels.len());
    }

    // ------------------------------------------------------------------
    // Box blur tests
    // ------------------------------------------------------------------

    #[test]
    fn box_blur_preserves_dimensions() {
        let pixels = solid_frame(10, 10, [200, 100, 50, 255]);
        let ctx = EffectContext::new(10, 10);
        let result = apply_box_blur(&pixels, &ctx, 2.0);
        assert_eq!(result.len(), pixels.len());
    }

    #[test]
    fn box_blur_solid_frame_unchanged() {
        let pixels = solid_frame(10, 10, [128, 128, 128, 255]);
        let ctx = EffectContext::new(10, 10);
        let result = apply_box_blur(&pixels, &ctx, 5.0);
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], 128);
            assert_eq!(chunk[3], 255);
        }
    }

    #[test]
    fn box_blur_reduces_gradient_range() {
        let pixels = gradient_frame(20, 20);
        let ctx = EffectContext::new(20, 20);
        let result = apply_box_blur(&pixels, &ctx, 5.0);
        let orig_max = pixels.iter().step_by(4).copied().max().unwrap_or(0);
        let res_max = result.iter().step_by(4).copied().max().unwrap_or(0);
        assert!(res_max <= orig_max);
    }

    #[test]
    fn box_blur_clamps_negative_radius() {
        let pixels = solid_frame(5, 5, [100, 100, 100, 255]);
        let ctx = EffectContext::new(5, 5);
        let result = apply_box_blur(&pixels, &ctx, -5.0);
        assert_eq!(result.len(), pixels.len());
    }

    // ------------------------------------------------------------------
    // Determinism tests
    // ------------------------------------------------------------------

    #[test]
    fn gaussian_blur_deterministic() {
        let pixels = gradient_frame(32, 32);
        let ctx = EffectContext::new(32, 32);
        let r1 = apply_gaussian_blur(&pixels, &ctx, 3.0);
        let r2 = apply_gaussian_blur(&pixels, &ctx, 3.0);
        assert_eq!(r1, r2);
    }

    #[test]
    fn box_blur_deterministic() {
        let pixels = gradient_frame(32, 32);
        let ctx = EffectContext::new(32, 32);
        let r1 = apply_box_blur(&pixels, &ctx, 3.0);
        let r2 = apply_box_blur(&pixels, &ctx, 3.0);
        assert_eq!(r1, r2);
    }

    #[test]
    fn gaussian_blur_10_runs_identical() {
        let pixels = gradient_frame(16, 16);
        let ctx = EffectContext::new(16, 16);
        let baseline = apply_gaussian_blur(&pixels, &ctx, 2.0);
        for i in 0..10 {
            let result = apply_gaussian_blur(&pixels, &ctx, 2.0);
            assert_eq!(result, baseline, "run {i} differs");
        }
    }

    // ------------------------------------------------------------------
    // Empty / edge case tests
    // ------------------------------------------------------------------

    #[test]
    fn blur_empty_pixels() {
        let ctx = EffectContext::new(0, 0);
        let result = apply_gaussian_blur(&[], &ctx, 3.0);
        assert!(result.is_empty());
    }

    #[test]
    fn blur_undersized_pixels() {
        let ctx = EffectContext::new(10, 10);
        let result = apply_gaussian_blur(&[0u8; 8], &ctx, 3.0);
        // Undersized input: returns a copy
        assert_eq!(result, [0u8; 8]);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("blur.rs");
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
                "blur.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("blur.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "blur.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_blur_module() {
        let source = include_str!("blur.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "blur.rs must not contain unsafe in production code"
        );
    }
}
