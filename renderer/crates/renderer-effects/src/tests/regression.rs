//! Golden snapshot / regression tests.
//!
//! Verifies known-good numeric values for every effect type with
//! fixed input. These tests lock down exact outputs to catch
//! regressions in effect implementations.

use super::*;

// ═══════════════════════════════════════════════════════════════════════
// Brightness golden tests
// ═══════════════════════════════════════════════════════════════════════

/// Golden: brightness(2.0) applied to [100,100,100,255] → [200,200,200,255].
#[test]
fn golden_brightness_double() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![100, 100, 100, 255];
    let result = engine
        .apply_single(&pixels, &ctx, &brightness_effect(2.0))
        .unwrap();
    assert_eq!(result, vec![200, 200, 200, 255]);
}

/// Golden: brightness(0.5) applied to [200,100,50,255] → [100,50,25,255].
#[test]
fn golden_brightness_half() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![200, 100, 50, 255];
    let result = engine
        .apply_single(&pixels, &ctx, &brightness_effect(0.5))
        .unwrap();
    assert_eq!(result, vec![100, 50, 25, 255]);
}

/// Golden: brightness(1.0) → identity.
#[test]
fn golden_brightness_identity() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![128, 64, 32, 200];
    let result = engine
        .apply_single(&pixels, &ctx, &brightness_effect(1.0))
        .unwrap();
    assert_eq!(result, vec![128, 64, 32, 200]);
}

/// Golden: brightness(3.0) clamps to 255.
#[test]
fn golden_brightness_clamp() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![200, 150, 100, 255];
    let result = engine
        .apply_single(&pixels, &ctx, &brightness_effect(3.0))
        .unwrap();
    assert_eq!(result[0], 255); // 200*3 = 600 → clamped
    assert_eq!(result[1], 255); // 150*3 = 450 → clamped
    assert_eq!(result[2], 255); // 100*3 = 300 → clamped
    assert_eq!(result[3], 255); // alpha unchanged
}

// ═══════════════════════════════════════════════════════════════════════
// Contrast golden tests
// ═══════════════════════════════════════════════════════════════════════

/// Golden: contrast(0.0) → all RGB become 128 (midpoint).
#[test]
fn golden_contrast_zero() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![200, 100, 50, 255];
    let result = engine
        .apply_single(&pixels, &ctx, &contrast_effect(0.0))
        .unwrap();
    assert_eq!(result[0], 128);
    assert_eq!(result[1], 128);
    assert_eq!(result[2], 128);
}

/// Golden: contrast(1.0) → identity.
#[test]
fn golden_contrast_identity() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![128, 64, 32, 200];
    let result = engine
        .apply_single(&pixels, &ctx, &contrast_effect(1.0))
        .unwrap();
    assert_eq!(result, vec![128, 64, 32, 200]);
}

// ═══════════════════════════════════════════════════════════════════════
// Grayscale golden tests
// ═══════════════════════════════════════════════════════════════════════

/// Golden: grayscale of [100,50,25,255] → R=G=B= luminance(100,50,25).
/// Luminance = 0.2126*100 + 0.7152*50 + 0.0722*25 = 21.26 + 35.76 + 1.805 = 58.825 → 59.
#[test]
fn golden_grayscale_luminance() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![100, 50, 25, 255];
    let result = engine
        .apply_single(&pixels, &ctx, &grayscale_effect())
        .unwrap();
    // ITU-R BT.709 luminance weights
    let expected = (0.2126_f64 * 100.0 + 0.7152 * 50.0 + 0.0722 * 25.0).round() as u8;
    assert_eq!(result[0], expected);
    assert_eq!(result[1], expected);
    assert_eq!(result[2], expected);
    assert_eq!(result[3], 255); // alpha unchanged
}

/// Golden: grayscale of white [255,255,255,255] → [255,255,255,255].
#[test]
fn golden_grayscale_white() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![255, 255, 255, 255];
    let result = engine
        .apply_single(&pixels, &ctx, &grayscale_effect())
        .unwrap();
    assert_eq!(result, vec![255, 255, 255, 255]);
}

/// Golden: grayscale of black [0,0,0,255] → [0,0,0,255].
#[test]
fn golden_grayscale_black() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![0, 0, 0, 255];
    let result = engine
        .apply_single(&pixels, &ctx, &grayscale_effect())
        .unwrap();
    assert_eq!(result, vec![0, 0, 0, 255]);
}

// ═══════════════════════════════════════════════════════════════════════
// Invert golden tests
// ═══════════════════════════════════════════════════════════════════════

/// Golden: invert of [200,100,50,255] → [55,155,205,255].
#[test]
fn golden_invert_basic() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![200, 100, 50, 255];
    let result = engine
        .apply_single(&pixels, &ctx, &invert_effect())
        .unwrap();
    assert_eq!(result[0], 55); // 255 - 200
    assert_eq!(result[1], 155); // 255 - 100
    assert_eq!(result[2], 205); // 255 - 50
    assert_eq!(result[3], 255); // alpha unchanged
}

/// Golden: invert of [0,0,0,255] → [255,255,255,255].
#[test]
fn golden_invert_black_to_white() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![0, 0, 0, 255];
    let result = engine
        .apply_single(&pixels, &ctx, &invert_effect())
        .unwrap();
    assert_eq!(result, vec![255, 255, 255, 255]);
}

/// Golden: invert applied twice → identity.
#[test]
fn golden_invert_double_is_identity() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![100, 150, 200, 128];
    let first = engine
        .apply_single(&pixels, &ctx, &invert_effect())
        .unwrap();
    let second = engine.apply_single(&first, &ctx, &invert_effect()).unwrap();
    assert_eq!(second, pixels);
}

// ═══════════════════════════════════════════════════════════════════════
// Sepia golden tests
// ═══════════════════════════════════════════════════════════════════════

/// Golden: sepia of white [255,255,255,255] → warm sepia tone.
/// Sepia matrix sums > 1.0 for R and G channels, causing both to
/// clamp to 255. B channel stays below 255.
#[test]
fn golden_sepia_white() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![255, 255, 255, 255];
    let result = engine.apply_single(&pixels, &ctx, &sepia_effect()).unwrap();
    // R and G both clamp to 255 (sepia matrix sums > 1.0 for R,G)
    assert_eq!(result[0], 255);
    assert_eq!(result[1], 255);
    // B channel: 0.272*255 + 0.534*255 + 0.131*255 = 238.9 → 239
    let expected_b = (0.272_f64 * 255.0 + 0.534 * 255.0 + 0.131 * 255.0).round() as u8;
    assert_eq!(result[2], expected_b);
    assert_eq!(result[3], 255);
}

/// Golden: sepia of black [0,0,0,255] → [0,0,0,255].
#[test]
fn golden_sepia_black() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![0, 0, 0, 255];
    let result = engine.apply_single(&pixels, &ctx, &sepia_effect()).unwrap();
    assert_eq!(result, vec![0, 0, 0, 255]);
}

// ═══════════════════════════════════════════════════════════════════════
// Opacity golden tests
// ═══════════════════════════════════════════════════════════════════════

/// Golden: opacity(0.5) of [100,150,200,200] → [100,150,200,100].
#[test]
fn golden_opacity_half() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![100, 150, 200, 200];
    let result = engine
        .apply_single(&pixels, &ctx, &opacity_effect(0.5))
        .unwrap();
    assert_eq!(result, vec![100, 150, 200, 100]);
}

/// Golden: opacity(0.0) → alpha becomes 0.
#[test]
fn golden_opacity_zero() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![100, 150, 200, 255];
    let result = engine
        .apply_single(&pixels, &ctx, &opacity_effect(0.0))
        .unwrap();
    assert_eq!(result[3], 0);
    assert_eq!(result[0], 100); // RGB unchanged
}

// ═══════════════════════════════════════════════════════════════════════
// Gamma golden tests
// ═══════════════════════════════════════════════════════════════════════

/// Golden: gamma(1.0) → identity.
#[test]
fn golden_gamma_identity() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![128, 64, 32, 200];
    let result = engine
        .apply_single(&pixels, &ctx, &gamma_effect(1.0))
        .unwrap();
    assert_eq!(result, vec![128, 64, 32, 200]);
}

// ═══════════════════════════════════════════════════════════════════════
// Blur golden tests (solid frame invariance)
// ═══════════════════════════════════════════════════════════════════════

/// Golden: any blur of a solid frame → unchanged.
#[test]
fn golden_gaussian_blur_solid_frame() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(4, 4);
    let pixels = solid_frame(4, 4, [128, 128, 128, 255]);
    let result = engine
        .apply_single(&pixels, &ctx, &gaussian_blur_effect(5.0))
        .unwrap();
    assert_eq!(result, pixels);
}

#[test]
fn golden_box_blur_solid_frame() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(4, 4);
    let pixels = solid_frame(4, 4, [128, 128, 128, 255]);
    let result = engine
        .apply_single(&pixels, &ctx, &box_blur_effect(5.0))
        .unwrap();
    assert_eq!(result, pixels);
}

// ═══════════════════════════════════════════════════════════════════════
// Border golden tests
// ═══════════════════════════════════════════════════════════════════════

/// Golden: border(1, red) on 4×4 → top row is red.
#[test]
fn golden_border_top_row() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(4, 4);
    let pixels = solid_frame(4, 4, [100, 100, 100, 255]);
    let result = engine
        .apply_single(&pixels, &ctx, &border_effect(1, [255, 0, 0, 255]))
        .unwrap();
    // Top row should be border color
    for x in 0..4 {
        let idx = x * 4;
        assert_eq!(result[idx], 255);
        assert_eq!(result[idx + 1], 0);
        assert_eq!(result[idx + 2], 0);
    }
}

// ═══════════════════════════════════════════════════════════════════════
// Crop golden tests
// ═══════════════════════════════════════════════════════════════════════

/// Golden: crop(1,1,2,2) from 4×4 → 2×2 with specific pixel values.
#[test]
fn golden_crop_specific_region() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(4, 4);
    // Create frame with unique pixel values
    let mut pixels = vec![0u8; 4 * 4 * 4];
    for y in 0..4 {
        for x in 0..4 {
            let idx = (y * 4 + x) * 4;
            pixels[idx] = (y * 4 + x) as u8 * 10;
            pixels[idx + 1] = 100;
            pixels[idx + 2] = 200;
            pixels[idx + 3] = 255;
        }
    }
    let (result, new_ctx) = engine
        .apply_single_with_context(&pixels, &ctx, &crop_effect(1, 1, 2, 2))
        .unwrap();
    assert_eq!(new_ctx.width(), 2);
    assert_eq!(new_ctx.height(), 2);
    // First pixel of crop region (1,1) → value = (1*4+1)*10 = 50
    assert_eq!(result[0], 50);
    assert_eq!(result[1], 100);
    assert_eq!(result[2], 200);
}

// ═══════════════════════════════════════════════════════════════════════
// Color overlay golden tests
// ═══════════════════════════════════════════════════════════════════════

/// Golden: color_overlay(white, 0.5) → RGB averaged with white.
#[test]
fn golden_color_overlay_half_white() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![100, 100, 100, 255];
    let effect = color_overlay_effect([200, 200, 200], 0.5);
    let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    // With 0.5 opacity overlay: result = pixel * 0.5 + overlay * 0.5
    // = 100 * 0.5 + 200 * 0.5 = 50 + 100 = 150
    assert_eq!(result[0], 150);
    assert_eq!(result[1], 150);
    assert_eq!(result[2], 150);
}

// ═══════════════════════════════════════════════════════════════════════
// Drop Shadow golden tests
// ═══════════════════════════════════════════════════════════════════════

/// Golden: drop shadow preserves original pixels.
#[test]
fn golden_drop_shadow_preserves_original() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(4, 4);
    let pixels = solid_frame(4, 4, [200, 200, 200, 255]);
    let effect = drop_shadow_effect(2.0, 2.0, 1.0, 0.5);
    let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    assert_eq!(result.len(), 4 * 4 * 4);
    // Original pixels should be preserved (shadow is added behind)
    assert_eq!(result, pixels);
}

// ═══════════════════════════════════════════════════════════════════════
// Glow golden tests
// ═══════════════════════════════════════════════════════════════════════

/// Golden: glow on dark frame → unchanged (below threshold).
#[test]
fn golden_glow_dark_frame_unchanged() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(4, 4);
    let pixels = solid_frame(4, 4, [20, 20, 20, 255]);
    let effect = glow_effect(2.0, 0.5, 1.0);
    let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    assert_eq!(result, pixels);
}

/// Golden: glow on bright frame → brightened.
#[test]
fn golden_glow_bright_frame_brightened() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(4, 4);
    let pixels = solid_frame(4, 4, [200, 200, 200, 255]);
    let effect = glow_effect(2.0, 0.5, 1.0);
    let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    // Bright pixels should be brightened
    assert!(result[0] >= 200, "glow should not darken bright pixels");
}

// ═══════════════════════════════════════════════════════════════════════
// Tint golden tests
// ═══════════════════════════════════════════════════════════════════════

/// Golden: tint(white, 0.0) → identity.
#[test]
fn golden_tint_zero_strength() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![100, 150, 200, 255];
    let result = engine
        .apply_single(&pixels, &ctx, &tint_effect([255, 0, 0], 0.0))
        .unwrap();
    assert_eq!(result, vec![100, 150, 200, 255]);
}

// ═══════════════════════════════════════════════════════════════════════
// Pipeline golden tests
// ═══════════════════════════════════════════════════════════════════════

/// Golden: brightness(2.0) → grayscale → exact luminance of doubled values.
#[test]
fn golden_pipeline_brightness_then_grayscale() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![100, 50, 25, 255];
    let effects = vec![brightness_effect(2.0), grayscale_effect()];
    let result = engine.apply_pipeline(&pixels, &ctx, &effects).unwrap();
    // brightness(2.0) → [200, 100, 50, 255]
    // grayscale → luminance(200, 100, 50) = 0.2126*200 + 0.7152*100 + 0.0722*50
    // = 42.52 + 71.52 + 3.61 = 117.65 → 118
    let expected_lum = (0.2126_f64 * 200.0 + 0.7152 * 100.0 + 0.0722 * 50.0).round() as u8;
    assert_eq!(result[0], expected_lum);
    assert_eq!(result[1], expected_lum);
    assert_eq!(result[2], expected_lum);
}

/// Golden: grayscale → brightness(2.0) → different result than above.
#[test]
fn golden_pipeline_grayscale_then_brightness() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![100, 50, 25, 255];
    let effects = vec![grayscale_effect(), brightness_effect(2.0)];
    let result = engine.apply_pipeline(&pixels, &ctx, &effects).unwrap();
    // grayscale → luminance(100, 50, 25) = 0.2126*100 + 0.7152*50 + 0.0722*25
    // = 21.26 + 35.76 + 1.805 = 58.825 → 59
    // brightness(2.0) → [118, 118, 118, 255]
    let lum = (0.2126_f64 * 100.0 + 0.7152 * 50.0 + 0.0722 * 25.0).round() as u8;
    let doubled = (lum as f64 * 2.0).min(255.0) as u8;
    assert_eq!(result[0], doubled);
    assert_eq!(result[1], doubled);
    assert_eq!(result[2], doubled);
}

/// Golden: invert → grayscale → known luminance of inverted values.
#[test]
fn golden_pipeline_invert_then_grayscale() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![100, 50, 25, 255];
    let effects = vec![invert_effect(), grayscale_effect()];
    let result = engine.apply_pipeline(&pixels, &ctx, &effects).unwrap();
    // invert → [155, 205, 230, 255]
    // grayscale → luminance(155, 205, 230) = 0.2126*155 + 0.7152*205 + 0.0722*230
    // = 32.953 + 146.616 + 16.606 = 196.175 → 196
    let expected_lum = (0.2126_f64 * 155.0 + 0.7152 * 205.0 + 0.0722 * 230.0).round() as u8;
    assert_eq!(result[0], expected_lum);
    assert_eq!(result[1], expected_lum);
    assert_eq!(result[2], expected_lum);
}
