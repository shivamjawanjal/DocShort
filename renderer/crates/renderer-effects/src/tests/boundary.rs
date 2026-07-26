//! Boundary / edge case tests.
//!
//! Verifies correct behaviour at limits and extremes: zero-size frames,
//! single-pixel frames, boundary parameter values for every effect type,
//! empty inputs, and error conditions.

use super::*;

// ═══════════════════════════════════════════════════════════════════════
// Frame boundary tests
// ═══════════════════════════════════════════════════════════════════════

/// Empty frame (0×0) — all effects should handle gracefully.
#[test]
fn boundary_empty_frame() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(0, 0);
    let effects = vec![
        brightness_effect(2.0),
        contrast_effect(1.5),
        grayscale_effect(),
        invert_effect(),
        sepia_effect(),
        opacity_effect(0.5),
    ];
    for effect in &effects {
        let result = engine.apply_single(&[], &ctx, effect);
        assert!(
            result.is_ok(),
            "effect {} failed on empty frame: {:?}",
            effect.effect_type,
            result.err()
        );
        assert!(result.unwrap().is_empty());
    }
}

/// Single-pixel frame (1×1).
#[test]
fn boundary_single_pixel_frame() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1, 1);
    let pixels = vec![128, 128, 128, 255];

    let effects = vec![
        brightness_effect(2.0),
        contrast_effect(1.5),
        grayscale_effect(),
        invert_effect(),
        sepia_effect(),
        opacity_effect(0.5),
    ];
    for effect in &effects {
        let result = engine.apply_single(&pixels, &ctx, effect);
        assert!(
            result.is_ok(),
            "effect {} failed on 1×1 frame: {:?}",
            effect.effect_type,
            result.err()
        );
        assert_eq!(result.unwrap().len(), 4);
    }
}

/// Very large frame dimensions (1000×1000) — should not panic or OOM.
#[test]
fn boundary_large_frame_dimensions() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(1000, 1000);
    let pixels = solid_frame(1000, 1000, [128, 128, 128, 255]);

    let effects = vec![
        brightness_effect(1.5),
        contrast_effect(1.2),
        opacity_effect(0.8),
    ];
    for effect in &effects {
        let result = engine.apply_single(&pixels, &ctx, effect);
        assert!(
            result.is_ok(),
            "effect {} failed on large frame",
            effect.effect_type
        );
        assert_eq!(result.unwrap().len(), 1000 * 1000 * 4);
    }
}

// ═══════════════════════════════════════════════════════════════════════
// Brightness boundary values
// ═══════════════════════════════════════════════════════════════════════

/// Brightness factor = 0.0 → all RGB channels become 0.
#[test]
fn boundary_brightness_zero() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(2, 2);
    let pixels = solid_frame(2, 2, [200, 150, 100, 255]);
    let result = engine
        .apply_single(&pixels, &ctx, &brightness_effect(0.0))
        .unwrap();
    for chunk in result.chunks_exact(4) {
        assert_eq!(chunk[0], 0);
        assert_eq!(chunk[1], 0);
        assert_eq!(chunk[2], 0);
        assert_eq!(chunk[3], 255); // alpha unchanged
    }
}

/// Brightness factor = 1.0 → identity (no change).
#[test]
fn boundary_brightness_identity() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(2, 2);
    let pixels = solid_frame(2, 2, [100, 150, 200, 255]);
    let result = engine
        .apply_single(&pixels, &ctx, &brightness_effect(1.0))
        .unwrap();
    assert_eq!(result, pixels);
}

/// Brightness factor = 100.0 → clamped to 255.
#[test]
fn boundary_brightness_extreme_high() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(2, 2);
    let pixels = solid_frame(2, 2, [100, 100, 100, 255]);
    let result = engine
        .apply_single(&pixels, &ctx, &brightness_effect(100.0))
        .unwrap();
    for chunk in result.chunks_exact(4) {
        assert_eq!(chunk[0], 255);
        assert_eq!(chunk[1], 255);
        assert_eq!(chunk[2], 255);
    }
}

// ═══════════════════════════════════════════════════════════════════════
// Contrast boundary values
// ═══════════════════════════════════════════════════════════════════════

/// Contrast factor = 0.0 → all RGB become midpoint (128).
#[test]
fn boundary_contrast_zero() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(2, 2);
    let pixels = solid_frame(2, 2, [200, 100, 50, 255]);
    let result = engine
        .apply_single(&pixels, &ctx, &contrast_effect(0.0))
        .unwrap();
    for chunk in result.chunks_exact(4) {
        assert_eq!(chunk[0], 128);
        assert_eq!(chunk[1], 128);
        assert_eq!(chunk[2], 128);
    }
}

/// Contrast factor = 1.0 → identity.
#[test]
fn boundary_contrast_identity() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(2, 2);
    let pixels = solid_frame(2, 2, [100, 150, 200, 255]);
    let result = engine
        .apply_single(&pixels, &ctx, &contrast_effect(1.0))
        .unwrap();
    assert_eq!(result, pixels);
}

// ═══════════════════════════════════════════════════════════════════════
// Opacity boundary values
// ═══════════════════════════════════════════════════════════════════════

/// Opacity = 0.0 → fully transparent (alpha = 0).
#[test]
fn boundary_opacity_zero() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(2, 2);
    let pixels = solid_frame(2, 2, [100, 150, 200, 255]);
    let result = engine
        .apply_single(&pixels, &ctx, &opacity_effect(0.0))
        .unwrap();
    for chunk in result.chunks_exact(4) {
        assert_eq!(chunk[3], 0);
        // RGB should be unchanged
        assert_eq!(chunk[0], 100);
    }
}

/// Opacity = 1.0 → identity.
#[test]
fn boundary_opacity_identity() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(2, 2);
    let pixels = solid_frame(2, 2, [100, 150, 200, 255]);
    let result = engine
        .apply_single(&pixels, &ctx, &opacity_effect(1.0))
        .unwrap();
    assert_eq!(result, pixels);
}

/// Opacity = 0.5 → alpha halved.
#[test]
fn boundary_opacity_half() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(2, 2);
    let pixels = solid_frame(2, 2, [100, 150, 200, 200]);
    let result = engine
        .apply_single(&pixels, &ctx, &opacity_effect(0.5))
        .unwrap();
    for chunk in result.chunks_exact(4) {
        assert_eq!(chunk[3], 100);
    }
}

// ═══════════════════════════════════════════════════════════════════════
// Blur boundary values
// ═══════════════════════════════════════════════════════════════════════

/// Gaussian blur radius = 0.1 → minimal blur, frame unchanged.
#[test]
fn boundary_gaussian_blur_minimal() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(2, 2);
    let pixels = solid_frame(2, 2, [128, 128, 128, 255]);
    let result = engine
        .apply_single(&pixels, &ctx, &gaussian_blur_effect(0.1))
        .unwrap();
    // Solid frame should remain unchanged under any blur radius
    assert_eq!(result, pixels);
}

/// Box blur radius = 0.1 → minimal blur, frame unchanged.
#[test]
fn boundary_box_blur_minimal() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(2, 2);
    let pixels = solid_frame(2, 2, [128, 128, 128, 255]);
    let result = engine
        .apply_single(&pixels, &ctx, &box_blur_effect(0.1))
        .unwrap();
    assert_eq!(result, pixels);
}

// ═══════════════════════════════════════════════════════════════════════
// Crop boundary values
// ═══════════════════════════════════════════════════════════════════════

/// Crop to 1×1 pixel.
#[test]
fn boundary_crop_single_pixel() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(10, 10);
    let pixels = solid_frame(10, 10, [100, 150, 200, 255]);
    let (result, new_ctx) = engine
        .apply_single_with_context(&pixels, &ctx, &crop_effect(5, 5, 1, 1))
        .unwrap();
    assert_eq!(new_ctx.width(), 1);
    assert_eq!(new_ctx.height(), 1);
    assert_eq!(result.len(), 4);
}

/// Crop to full frame → identity.
#[test]
fn boundary_crop_full_frame() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(10, 10);
    let pixels = solid_frame(10, 10, [100, 150, 200, 255]);
    let (result, new_ctx) = engine
        .apply_single_with_context(&pixels, &ctx, &crop_effect(0, 0, 10, 10))
        .unwrap();
    assert_eq!(new_ctx.width(), 10);
    assert_eq!(new_ctx.height(), 10);
    assert_eq!(result, pixels);
}

/// Crop at exact frame boundary.
#[test]
fn boundary_crop_at_boundary() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(10, 10);
    let pixels = solid_frame(10, 10, [100, 150, 200, 255]);
    let (result, new_ctx) = engine
        .apply_single_with_context(&pixels, &ctx, &crop_effect(8, 8, 2, 2))
        .unwrap();
    assert_eq!(new_ctx.width(), 2);
    assert_eq!(new_ctx.height(), 2);
    assert_eq!(result.len(), 2 * 2 * 4);
}

// ═══════════════════════════════════════════════════════════════════════
// Border boundary values
// ═══════════════════════════════════════════════════════════════════════

/// Border thickness = 0 → frame unchanged.
#[test]
fn boundary_border_zero_thickness() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(10, 10);
    let pixels = solid_frame(10, 10, [100, 150, 200, 255]);
    let result = engine
        .apply_single(&pixels, &ctx, &border_effect(0, [255, 0, 0, 255]))
        .unwrap();
    assert_eq!(result, pixels);
}

/// Border fills entire frame (thickness = 5 on 10×10 frame).
///
/// With thickness 5 on a 10×10 frame, the top border covers y=0..5
/// and the bottom covers y=5..10 — the entire frame is border.
#[test]
fn boundary_border_fills_frame() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(10, 10);
    let pixels = solid_frame(10, 10, [100, 150, 200, 255]);
    let result = engine
        .apply_single(&pixels, &ctx, &border_effect(5, [255, 0, 0, 255]))
        .unwrap();
    // Center pixel (4,4) is within the top border (y=4 < thickness=5)
    let center = &result[(4 * 10 + 4) * 4..(4 * 10 + 4) * 4 + 4];
    assert_eq!(center, &[255, 0, 0, 255]);
    // Every pixel should be the border color
    for chunk in result.chunks_exact(4) {
        assert_eq!(chunk, &[255, 0, 0, 255]);
    }
}

// ═══════════════════════════════════════════════════════════════════════
// Glow boundary values
// ═══════════════════════════════════════════════════════════════════════

/// Glow with threshold = 1.0 → no pixels glow (all below threshold).
#[test]
fn boundary_glow_max_threshold() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(2, 2);
    let pixels = solid_frame(2, 2, [100, 100, 100, 255]);
    let effect = glow_effect(2.0, 1.0, 1.0);
    let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    // No pixels above threshold → output should be unchanged
    assert_eq!(result, pixels);
}

/// Glow with intensity = 0.0 → no glow applied.
#[test]
fn boundary_glow_zero_intensity() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(2, 2);
    let pixels = solid_frame(2, 2, [200, 200, 200, 255]);
    let effect = glow_effect(2.0, 0.5, 0.0);
    let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    assert_eq!(result, pixels);
}

// ═══════════════════════════════════════════════════════════════════════
// Drop Shadow boundary values
// ═══════════════════════════════════════════════════════════════════════

/// Drop shadow with zero offset → shadow directly behind.
#[test]
fn boundary_drop_shadow_zero_offset() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(4, 4);
    let pixels = solid_frame(4, 4, [200, 200, 200, 255]);
    let effect = drop_shadow_effect(0.0, 0.0, 1.0, 0.5);
    let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    assert_eq!(result.len(), 4 * 4 * 4);
}

/// Drop shadow with zero opacity → no visible shadow.
#[test]
fn boundary_drop_shadow_zero_opacity() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(4, 4);
    let pixels = solid_frame(4, 4, [200, 200, 200, 255]);
    let effect = drop_shadow_effect(5.0, 5.0, 2.0, 0.0);
    let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    // With zero shadow opacity, output should match input
    assert_eq!(result, pixels);
}

// ═══════════════════════════════════════════════════════════════════════
// Color overlay boundary values
// ═══════════════════════════════════════════════════════════════════════

/// Color overlay with opacity = 0.0 → no change.
#[test]
fn boundary_color_overlay_zero_opacity() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(2, 2);
    let pixels = solid_frame(2, 2, [100, 150, 200, 255]);
    let effect = color_overlay_effect([255, 0, 0], 0.0);
    let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    assert_eq!(result, pixels);
}

/// Color overlay with opacity = 1.0 → full replacement of RGB.
#[test]
fn boundary_color_overlay_full_opacity() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(2, 2);
    let pixels = solid_frame(2, 2, [100, 150, 200, 255]);
    let effect = color_overlay_effect([255, 0, 0], 1.0);
    let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    for chunk in result.chunks_exact(4) {
        assert_eq!(chunk[0], 255);
        assert_eq!(chunk[1], 0);
        assert_eq!(chunk[2], 0);
        assert_eq!(chunk[3], 255); // alpha unchanged
    }
}

// ═══════════════════════════════════════════════════════════════════════
// Tint boundary values
// ═══════════════════════════════════════════════════════════════════════

/// Tint with strength = 0.0 → no change.
#[test]
fn boundary_tint_zero_strength() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(2, 2);
    let pixels = solid_frame(2, 2, [100, 150, 200, 255]);
    let effect = tint_effect([255, 0, 0], 0.0);
    let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    assert_eq!(result, pixels);
}

/// Tint with strength = 1.0 → full tint.
#[test]
fn boundary_tint_full_strength() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(2, 2);
    let pixels = solid_frame(2, 2, [100, 150, 200, 255]);
    let effect = tint_effect([255, 0, 0], 1.0);
    let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    assert_eq!(result.len(), 2 * 2 * 4);
}

// ═══════════════════════════════════════════════════════════════════════
// Pipeline boundary tests
// ═══════════════════════════════════════════════════════════════════════

/// Empty pipeline → passthrough.
#[test]
fn boundary_empty_pipeline() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(2, 2);
    let pixels = solid_frame(2, 2, [100, 150, 200, 255]);
    let result = engine.apply_pipeline(&pixels, &ctx, &[]).unwrap();
    assert_eq!(result, pixels);
}

/// Single-effect pipeline.
#[test]
fn boundary_single_effect_pipeline() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(2, 2);
    let pixels = solid_frame(2, 2, [100, 100, 100, 255]);
    let result = engine
        .apply_pipeline(&pixels, &ctx, &[brightness_effect(2.0)])
        .unwrap();
    for chunk in result.chunks_exact(4) {
        assert_eq!(chunk[0], 200);
    }
}

/// Pipeline with 10 effects chained.
#[test]
fn boundary_ten_effect_pipeline() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(4, 4);
    let pixels = solid_frame(4, 4, [128, 128, 128, 255]);
    let effects: Vec<Effect> = (0..10)
        .map(|_| brightness_effect(1.0)) // identity — should not change
        .collect();
    let result = engine.apply_pipeline(&pixels, &ctx, &effects).unwrap();
    assert_eq!(result, pixels);
}

// ═══════════════════════════════════════════════════════════════════════
// Error variant display tests
// ═══════════════════════════════════════════════════════════════════════

/// All EffectError variants produce non-empty display strings.
#[test]
fn boundary_all_error_variants_display() {
    let errors = [
        EffectError::InvalidParameter {
            effect_name: "Brightness".into(),
            param_name: "factor".into(),
            message: "must be non-negative".into(),
        },
        EffectError::InvalidDimensions {
            message: "width is 0".into(),
        },
        EffectError::UnsupportedEffect {
            effect_name: "UnknownEffect".into(),
            message: "unknown effect".into(),
        },
        EffectError::Internal {
            message: "test error".into(),
        },
        EffectError::MissingParameter {
            effect_name: "Blur".into(),
            param_name: "radius".into(),
            message: "missing radius".into(),
        },
    ];
    for error in &errors {
        let display = format!("{error}");
        assert!(
            !display.is_empty(),
            "EffectError display should not be empty"
        );
    }
}

/// EffectError implements std::error::Error.
#[test]
fn boundary_error_is_std_error() {
    let error = EffectError::Internal {
        message: "test".into(),
    };
    let _ = &error as &dyn std::error::Error;
}
