//! Stress tests.
//!
//! Verifies correct behaviour under high load: large pipelines,
//! large frame dimensions, maximum effect parameters, and rapid
//! alternation between different effects.

use super::*;

/// Stress test: pipeline with 50 identity effects.
#[test]
fn stress_50_effect_pipeline() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(16, 16);
    let pixels = solid_frame(16, 16, [128, 128, 128, 255]);
    let effects: Vec<Effect> = (0..50)
        .map(|_| brightness_effect(1.0)) // identity
        .collect();
    let result = engine.apply_pipeline(&pixels, &ctx, &effects).unwrap();
    assert_eq!(
        result, pixels,
        "50 identity effects should not change frame"
    );
}

/// Stress test: pipeline with 50 brightness effects (non-identity).
#[test]
fn stress_50_brightness_pipeline() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(4, 4);
    let pixels = solid_frame(4, 4, [100, 100, 100, 255]);
    let effects: Vec<Effect> = (0..50)
        .map(|_| brightness_effect(1.01)) // slight increase each time
        .collect();
    let result = engine.apply_pipeline(&pixels, &ctx, &effects).unwrap();
    // After 50 brightness(1.01) applications: 100 × 1.01^50 ≈ 164.5
    // Values should have grown significantly but may not reach 255
    for chunk in result.chunks_exact(4) {
        assert!(
            chunk[0] > 100,
            "brightness should increase pixels: got {}",
            chunk[0]
        );
        // Alpha channel should be unchanged
        assert_eq!(chunk[3], 255);
    }
}

/// Stress test: large frame (100×100 = 10000 pixels).
#[test]
fn stress_large_frame_100x100() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(100, 100);
    let pixels = solid_frame(100, 100, [128, 128, 128, 255]);
    let effects = vec![
        brightness_effect(1.5),
        contrast_effect(1.2),
        grayscale_effect(),
        invert_effect(),
        sepia_effect(),
    ];
    let result = engine.apply_pipeline(&pixels, &ctx, &effects).unwrap();
    assert_eq!(result.len(), 100 * 100 * 4);
}

/// Stress test: rapid alternation between different effects.
#[test]
fn stress_rapid_effect_alternation() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(4, 4);
    let pixels = solid_frame(4, 4, [128, 128, 128, 255]);

    // Alternate between brightness and grayscale 100 times
    let mut effects = Vec::new();
    for i in 0..100 {
        if i % 2 == 0 {
            effects.push(brightness_effect(1.01));
        } else {
            effects.push(grayscale_effect());
        }
    }
    let result = engine.apply_pipeline(&pixels, &ctx, &effects).unwrap();
    assert_eq!(result.len(), 4 * 4 * 4);
}

/// Stress test: pipeline with all 16 effect types (one of each).
#[test]
fn stress_all_effect_types_pipeline() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(8, 8);
    let pixels = solid_frame(8, 8, [128, 128, 128, 255]);
    let effects = vec![
        brightness_effect(1.1),
        contrast_effect(1.1),
        saturation_effect(1.1),
        gamma_effect(1.1),
        opacity_effect(0.95),
        gaussian_blur_effect(1.0),
        box_blur_effect(1.0),
        drop_shadow_effect(1.0, 1.0, 1.0, 0.3),
        glow_effect(1.0, 0.5, 0.5),
        color_overlay_effect([128, 128, 128], 0.1),
        tint_effect([128, 128, 128], 0.1),
        border_effect(1, [100, 100, 100, 255]),
        crop_effect(1, 1, 6, 6),
        grayscale_effect(),
        invert_effect(),
        sepia_effect(),
    ];
    let result = engine.apply_pipeline(&pixels, &ctx, &effects).unwrap();
    // After crop, frame should be 6×6
    assert_eq!(result.len(), 6 * 6 * 4);
}

/// Stress test: 1000 determinism check in rapid succession.
#[test]
fn stress_1000_rapid_determinism() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(4, 4);
    let pixels = solid_frame(4, 4, [100, 150, 200, 255]);
    let effects = vec![brightness_effect(1.5), grayscale_effect()];

    let reference = engine.apply_pipeline(&pixels, &ctx, &effects).unwrap();
    for _ in 0..1000 {
        let result = engine.apply_pipeline(&pixels, &ctx, &effects).unwrap();
        assert_eq!(reference, result);
    }
}

/// Stress test: alternating crop sizes.
#[test]
fn stress_alternating_crops() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(16, 16);
    let pixels = solid_frame(16, 16, [128, 128, 128, 255]);

    // Apply crop → brightness → crop → brightness ... 16 times
    // Each crop reduces the frame: 16→15→14→…→1
    let mut effects = Vec::new();
    for i in 0..16u32 {
        let size = 16 - i; // 16, 15, 14, …, 1
        effects.push(crop_effect(0, 0, size, size));
        effects.push(brightness_effect(1.01));
    }
    let result = engine.apply_pipeline(&pixels, &ctx, &effects).unwrap();
    // Final crop is 1×1, then brightness applied
    assert_eq!(result.len(), 4);
}

/// Stress test: maximum blur radius.
#[test]
fn stress_maximum_blur_radius() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(8, 8);
    let pixels = solid_frame(8, 8, [128, 128, 128, 255]);
    let effect = gaussian_blur_effect(100.0);
    let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    // Solid frame should remain unchanged under any blur radius
    assert_eq!(result, pixels);
}

/// Stress test: many validation calls.
#[test]
fn stress_many_validation_calls() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(100, 100);

    for _ in 0..1000 {
        let effect = brightness_effect(1.5);
        assert!(engine.validate(&effect, &ctx).is_ok());
    }
}
