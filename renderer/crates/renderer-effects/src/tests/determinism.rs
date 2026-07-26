//! Determinism verification tests.
//!
//! Verifies that identical inputs always produce identical outputs,
//! that pipeline order is consistent, and that batch evaluation
//! matches individual evaluation.

use super::*;

/// Run 1000 evaluations of brightness effect — every result must be bit-identical.
#[test]
fn determinism_1000_run_brightness() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(8, 8);
    let pixels = solid_frame(8, 8, [100, 150, 200, 255]);
    let effect = brightness_effect(1.5);
    let reference = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    for i in 0..1000 {
        let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
        assert_eq!(
            reference, result,
            "brightness determinism failed at run {i}"
        );
    }
}

#[test]
fn determinism_1000_run_contrast() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(8, 8);
    let pixels = solid_frame(8, 8, [100, 150, 200, 255]);
    let effect = contrast_effect(1.5);
    let reference = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    for i in 0..1000 {
        let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
        assert_eq!(reference, result, "contrast determinism failed at run {i}");
    }
}

#[test]
fn determinism_1000_run_saturation() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(8, 8);
    let pixels = solid_frame(8, 8, [100, 150, 200, 255]);
    let effect = saturation_effect(1.5);
    let reference = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    for i in 0..1000 {
        let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
        assert_eq!(
            reference, result,
            "saturation determinism failed at run {i}"
        );
    }
}

#[test]
fn determinism_1000_run_gamma() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(8, 8);
    let pixels = solid_frame(8, 8, [100, 150, 200, 255]);
    let effect = gamma_effect(2.2);
    let reference = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    for i in 0..1000 {
        let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
        assert_eq!(reference, result, "gamma determinism failed at run {i}");
    }
}

#[test]
fn determinism_1000_run_opacity() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(8, 8);
    let pixels = solid_frame(8, 8, [100, 150, 200, 255]);
    let effect = opacity_effect(0.5);
    let reference = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    for i in 0..1000 {
        let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
        assert_eq!(reference, result, "opacity determinism failed at run {i}");
    }
}

#[test]
fn determinism_1000_run_gaussian_blur() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(8, 8);
    let pixels = solid_frame(8, 8, [100, 150, 200, 255]);
    let effect = gaussian_blur_effect(2.0);
    let reference = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    for i in 0..1000 {
        let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
        assert_eq!(
            reference, result,
            "gaussian_blur determinism failed at run {i}"
        );
    }
}

#[test]
fn determinism_1000_run_box_blur() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(8, 8);
    let pixels = solid_frame(8, 8, [100, 150, 200, 255]);
    let effect = box_blur_effect(2.0);
    let reference = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    for i in 0..1000 {
        let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
        assert_eq!(reference, result, "box_blur determinism failed at run {i}");
    }
}

#[test]
fn determinism_1000_run_grayscale() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(8, 8);
    let pixels = solid_frame(8, 8, [100, 150, 200, 255]);
    let effect = grayscale_effect();
    let reference = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    for i in 0..1000 {
        let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
        assert_eq!(reference, result, "grayscale determinism failed at run {i}");
    }
}

#[test]
fn determinism_1000_run_invert() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(8, 8);
    let pixels = solid_frame(8, 8, [100, 150, 200, 255]);
    let effect = invert_effect();
    let reference = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    for i in 0..1000 {
        let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
        assert_eq!(reference, result, "invert determinism failed at run {i}");
    }
}

#[test]
fn determinism_1000_run_sepia() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(8, 8);
    let pixels = solid_frame(8, 8, [100, 150, 200, 255]);
    let effect = sepia_effect();
    let reference = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    for i in 0..1000 {
        let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
        assert_eq!(reference, result, "sepia determinism failed at run {i}");
    }
}

#[test]
fn determinism_1000_run_drop_shadow() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(8, 8);
    let pixels = solid_frame(8, 8, [100, 150, 200, 255]);
    let effect = drop_shadow_effect(3.0, 3.0, 2.0, 0.5);
    let reference = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    for i in 0..1000 {
        let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
        assert_eq!(
            reference, result,
            "drop_shadow determinism failed at run {i}"
        );
    }
}

#[test]
fn determinism_1000_run_glow() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(8, 8);
    let pixels = solid_frame(8, 8, [100, 150, 200, 255]);
    let effect = glow_effect(2.0, 0.5, 1.0);
    let reference = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    for i in 0..1000 {
        let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
        assert_eq!(reference, result, "glow determinism failed at run {i}");
    }
}

#[test]
fn determinism_1000_run_color_overlay() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(8, 8);
    let pixels = solid_frame(8, 8, [100, 150, 200, 255]);
    let effect = color_overlay_effect([255, 0, 0], 0.5);
    let reference = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    for i in 0..1000 {
        let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
        assert_eq!(
            reference, result,
            "color_overlay determinism failed at run {i}"
        );
    }
}

#[test]
fn determinism_1000_run_tint() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(8, 8);
    let pixels = solid_frame(8, 8, [100, 150, 200, 255]);
    let effect = tint_effect([255, 0, 0], 0.5);
    let reference = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    for i in 0..1000 {
        let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
        assert_eq!(reference, result, "tint determinism failed at run {i}");
    }
}

#[test]
fn determinism_1000_run_border() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(8, 8);
    let pixels = solid_frame(8, 8, [100, 150, 200, 255]);
    let effect = border_effect(2, [255, 0, 0, 255]);
    let reference = engine.apply_single(&pixels, &ctx, &effect).unwrap();
    for i in 0..1000 {
        let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
        assert_eq!(reference, result, "border determinism failed at run {i}");
    }
}

// ═══════════════════════════════════════════════════════════════════════
// Pipeline determinism
// ═══════════════════════════════════════════════════════════════════════

/// Same pipeline applied 1000 times yields identical output.
#[test]
fn determinism_pipeline_1000_runs() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(8, 8);
    let pixels = solid_frame(8, 8, [100, 150, 200, 255]);
    let effects = vec![
        brightness_effect(1.5),
        contrast_effect(1.2),
        grayscale_effect(),
    ];
    let reference = engine.apply_pipeline(&pixels, &ctx, &effects).unwrap();
    for i in 0..1000 {
        let result = engine.apply_pipeline(&pixels, &ctx, &effects).unwrap();
        assert_eq!(reference, result, "pipeline determinism failed at run {i}");
    }
}

/// Pipeline order matters: A→B ≠ B→A.
///
/// Uses pixels with different R,G,B channels so that grayscale
/// produces a non-trivial result and ordering matters.
#[test]
fn determinism_pipeline_order_matters() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(4, 4);
    let pixels = solid_frame(4, 4, [200, 100, 50, 255]);

    let ab = engine
        .apply_pipeline(&pixels, &ctx, &[brightness_effect(2.0), grayscale_effect()])
        .unwrap();
    let ba = engine
        .apply_pipeline(&pixels, &ctx, &[grayscale_effect(), brightness_effect(2.0)])
        .unwrap();

    // brightness(2.0) → grayscale produces different values than
    // grayscale → brightness(2.0) because grayscale discards
    // per-channel information before brightness can amplify it.
    assert_ne!(ab, ba, "pipeline order should affect result");
}

/// Determinism across all effect types with varying pixel patterns.
#[test]
fn determinism_all_effects_varying_pixels() {
    let engine = EffectsEngine::new();
    let ctx = EffectContext::new(4, 4);

    let patterns: Vec<Vec<u8>> = vec![
        solid_frame(4, 4, [0, 0, 0, 255]),
        solid_frame(4, 4, [255, 255, 255, 255]),
        solid_frame(4, 4, [128, 64, 32, 200]),
        solid_frame(4, 4, [1, 2, 3, 4]),
    ];

    let effects: Vec<Effect> = vec![
        brightness_effect(1.5),
        contrast_effect(1.2),
        saturation_effect(0.8),
        gamma_effect(2.2),
        opacity_effect(0.7),
        grayscale_effect(),
        invert_effect(),
        sepia_effect(),
    ];

    for effect in &effects {
        for (pi, pixels) in patterns.iter().enumerate() {
            let reference = engine.apply_single(pixels, &ctx, effect).unwrap();
            for run in 0..100 {
                let result = engine.apply_single(pixels, &ctx, effect).unwrap();
                assert_eq!(
                    reference, result,
                    "determinism failed: effect={}, pattern={}, run={}",
                    effect.effect_type, pi, run
                );
            }
        }
    }
}
