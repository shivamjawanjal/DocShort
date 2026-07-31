//! Production hardening tests for `renderer-effects`.
//!
//! This module contains architecture compliance verification,
//! determinism verification, stress testing, boundary/edge case,
//! and golden snapshot regression tests.
//!
//! These tests verify that the crate is production-ready:
//!
//! - **Architecture compliance** — no forbidden patterns, correct deps
//! - **Determinism** — identical input always produces identical output
//! - **Stress** — correct behaviour under high load
//! - **Boundary** — edge cases at limits and extremes
//! - **Golden snapshots** — known-good regression values

mod architecture;
mod boundary;
mod determinism;
mod regression;
mod stress;

use crate::context::EffectContext;
use crate::effect::{
    BlurParams, BlurType, BorderParams, BrightnessParams, ColorOverlayParams, ContrastParams,
    CropParams, DropShadowParams, Effect, EffectParams, EffectType, GammaParams, GlowParams,
    OpacityParams, SaturationParams, TintParams,
};
use crate::error::EffectError;
use crate::pipeline::EffectsPipeline;
use crate::validator::EffectValidator;
use crate::EffectsEngine;

// ═══════════════════════════════════════════════════════════════════════
// Source modules — all production code files
// ═══════════════════════════════════════════════════════════════════════

/// All source modules that ship production code.
const ALL_MODULES: &[(&str, &str)] = &[
    ("lib.rs", include_str!("../lib.rs")),
    ("aitl.rs", include_str!("../aitl.rs")),
    ("blur.rs", include_str!("../blur.rs")),
    ("border.rs", include_str!("../border.rs")),
    ("color.rs", include_str!("../color.rs")),
    ("context.rs", include_str!("../context.rs")),
    ("crop.rs", include_str!("../crop.rs")),
    ("effect.rs", include_str!("../effect.rs")),
    ("error.rs", include_str!("../error.rs")),
    ("glow.rs", include_str!("../glow.rs")),
    ("opacity.rs", include_str!("../opacity.rs")),
    ("pipeline.rs", include_str!("../pipeline.rs")),
    ("shadow.rs", include_str!("../shadow.rs")),
    ("validator.rs", include_str!("../validator.rs")),
];

// ═══════════════════════════════════════════════════════════════════════
// Helper utilities
// ═══════════════════════════════════════════════════════════════════════

/// Extract the production code section (before `#[cfg(test)]`) from source.
/// Skips doc comment lines (/// or //!) since they are not executable code.
fn production_code(source: &str) -> String {
    source
        .lines()
        .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
        .filter(|l| {
            let trimmed = l.trim();
            !trimmed.starts_with("///") && !trimmed.starts_with("//!")
        })
        .collect::<Vec<_>>()
        .join("\n")
}

/// Create a solid RGBA frame with the given dimensions and color.
fn solid_frame(w: u32, h: u32, color: [u8; 4]) -> Vec<u8> {
    let mut pixels = vec![0u8; (w * h * 4) as usize];
    for chunk in pixels.chunks_exact_mut(4) {
        chunk.copy_from_slice(&color);
    }
    pixels
}

/// Create a standard 100x100 test context.
#[allow(dead_code)]
fn test_context() -> EffectContext {
    EffectContext::new(100, 100)
}

/// Create a standard 100x100 test frame (mid-gray).
#[allow(dead_code)]
fn test_frame() -> Vec<u8> {
    solid_frame(100, 100, [128, 128, 128, 255])
}

/// Create a brightness effect with the given factor.
#[allow(dead_code)]
fn brightness_effect(factor: f64) -> Effect {
    Effect {
        effect_type: EffectType::Brightness,
        params: EffectParams::Brightness(BrightnessParams { factor }),
    }
}

/// Create a contrast effect with the given factor.
#[allow(dead_code)]
fn contrast_effect(factor: f64) -> Effect {
    Effect {
        effect_type: EffectType::Contrast,
        params: EffectParams::Contrast(ContrastParams { factor }),
    }
}

/// Create a saturation effect with the given factor.
#[allow(dead_code)]
fn saturation_effect(factor: f64) -> Effect {
    Effect {
        effect_type: EffectType::Saturation,
        params: EffectParams::Saturation(SaturationParams { factor }),
    }
}

/// Create a gamma effect with the given gamma value.
#[allow(dead_code)]
fn gamma_effect(gamma: f64) -> Effect {
    Effect {
        effect_type: EffectType::Gamma,
        params: EffectParams::Gamma(GammaParams { gamma }),
    }
}

/// Create an opacity effect with the given factor.
#[allow(dead_code)]
fn opacity_effect(factor: f64) -> Effect {
    Effect {
        effect_type: EffectType::Opacity,
        params: EffectParams::Opacity(OpacityParams { factor }),
    }
}

/// Create a Gaussian blur effect with the given radius.
#[allow(dead_code)]
fn gaussian_blur_effect(radius: f64) -> Effect {
    Effect {
        effect_type: EffectType::GaussianBlur,
        params: EffectParams::GaussianBlur(BlurParams {
            radius,
            blur_type: BlurType::Gaussian,
        }),
    }
}

/// Create a box blur effect with the given radius.
#[allow(dead_code)]
fn box_blur_effect(radius: f64) -> Effect {
    Effect {
        effect_type: EffectType::BoxBlur,
        params: EffectParams::BoxBlur(BlurParams {
            radius,
            blur_type: BlurType::Box,
        }),
    }
}

/// Create a drop shadow effect.
#[allow(dead_code)]
fn drop_shadow_effect(offset_x: f64, offset_y: f64, blur_radius: f64, opacity: f64) -> Effect {
    Effect {
        effect_type: EffectType::DropShadow,
        params: EffectParams::DropShadow(DropShadowParams {
            offset_x,
            offset_y,
            blur_radius,
            color: [0, 0, 0],
            opacity,
        }),
    }
}

/// Create a glow effect.
#[allow(dead_code)]
fn glow_effect(radius: f64, threshold: f64, intensity: f64) -> Effect {
    Effect {
        effect_type: EffectType::Glow,
        params: EffectParams::Glow(GlowParams {
            radius,
            threshold,
            intensity,
        }),
    }
}

/// Create a color overlay effect.
#[allow(dead_code)]
fn color_overlay_effect(color: [u8; 3], opacity: f64) -> Effect {
    Effect {
        effect_type: EffectType::ColorOverlay,
        params: EffectParams::ColorOverlay(ColorOverlayParams { color, opacity }),
    }
}

/// Create a tint effect.
#[allow(dead_code)]
fn tint_effect(color: [u8; 3], strength: f64) -> Effect {
    Effect {
        effect_type: EffectType::Tint,
        params: EffectParams::Tint(TintParams { color, strength }),
    }
}

/// Create a border effect.
#[allow(dead_code)]
fn border_effect(thickness: u32, color: [u8; 4]) -> Effect {
    Effect {
        effect_type: EffectType::Border,
        params: EffectParams::Border(BorderParams { thickness, color }),
    }
}

/// Create a crop effect.
#[allow(dead_code)]
fn crop_effect(x: u32, y: u32, width: u32, height: u32) -> Effect {
    Effect {
        effect_type: EffectType::Crop,
        params: EffectParams::Crop(CropParams {
            x,
            y,
            width,
            height,
        }),
    }
}

/// Create a grayscale effect.
#[allow(dead_code)]
fn grayscale_effect() -> Effect {
    Effect {
        effect_type: EffectType::Grayscale,
        params: EffectParams::Grayscale,
    }
}

/// Create an invert effect.
#[allow(dead_code)]
fn invert_effect() -> Effect {
    Effect {
        effect_type: EffectType::Invert,
        params: EffectParams::Invert,
    }
}

/// Create a sepia effect.
#[allow(dead_code)]
fn sepia_effect() -> Effect {
    Effect {
        effect_type: EffectType::Sepia,
        params: EffectParams::Sepia,
    }
}

// ═══════════════════════════════════════════════════════════════════════
// Engine-level tests (migrated from lib.rs inline mod tests)
// ═══════════════════════════════════════════════════════════════════════

#[cfg(test)]
mod engine {
    use super::*;

    // ------------------------------------------------------------------
    // Engine construction tests
    // ------------------------------------------------------------------

    #[test]
    fn engine_new() {
        let _engine = EffectsEngine::new();
    }

    #[test]
    fn engine_default() {
        let _engine = EffectsEngine;
    }

    // ------------------------------------------------------------------
    // Validate tests
    // ------------------------------------------------------------------

    #[test]
    fn engine_validate_valid_effect() {
        let engine = EffectsEngine::new();
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Brightness,
            params: EffectParams::Brightness(BrightnessParams { factor: 1.5 }),
        };
        assert!(engine.validate(&effect, &ctx).is_ok());
    }

    #[test]
    fn engine_validate_invalid_effect() {
        let engine = EffectsEngine::new();
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Brightness,
            params: EffectParams::Brightness(BrightnessParams { factor: -1.0 }),
        };
        assert!(engine.validate(&effect, &ctx).is_err());
    }

    #[test]
    fn engine_validate_pipeline_valid() {
        let engine = EffectsEngine::new();
        let ctx = EffectContext::new(100, 100);
        let effects = vec![
            Effect {
                effect_type: EffectType::Brightness,
                params: EffectParams::Brightness(BrightnessParams { factor: 1.2 }),
            },
            Effect {
                effect_type: EffectType::Grayscale,
                params: EffectParams::Grayscale,
            },
        ];
        assert!(engine.validate_pipeline(&effects, &ctx).is_ok());
    }

    #[test]
    fn engine_validate_pipeline_invalid() {
        let engine = EffectsEngine::new();
        let ctx = EffectContext::new(100, 100);
        let effects = vec![Effect {
            effect_type: EffectType::Opacity,
            params: EffectParams::Opacity(OpacityParams { factor: 2.0 }),
        }];
        assert!(engine.validate_pipeline(&effects, &ctx).is_err());
    }

    // ------------------------------------------------------------------
    // Apply single tests
    // ------------------------------------------------------------------

    #[test]
    fn engine_apply_single_brightness() {
        let engine = EffectsEngine::new();
        let ctx = EffectContext::new(10, 10);
        let pixels = solid_frame(10, 10, [100, 100, 100, 255]);
        let effect = Effect {
            effect_type: EffectType::Brightness,
            params: EffectParams::Brightness(BrightnessParams { factor: 2.0 }),
        };
        let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], 200);
        }
    }

    #[test]
    fn engine_apply_single_invert() {
        let engine = EffectsEngine::new();
        let ctx = EffectContext::new(10, 10);
        let pixels = solid_frame(10, 10, [200, 100, 50, 255]);
        let effect = Effect {
            effect_type: EffectType::Invert,
            params: EffectParams::Invert,
        };
        let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
        assert_eq!(result[0], 55); // 255 - 200
        assert_eq!(result[1], 155); // 255 - 100
        assert_eq!(result[2], 205); // 255 - 50
        assert_eq!(result[3], 255); // alpha unchanged
    }

    #[test]
    fn engine_apply_single_grayscale() {
        let engine = EffectsEngine::new();
        let ctx = EffectContext::new(10, 10);
        let pixels = solid_frame(10, 10, [100, 50, 25, 255]);
        let effect = Effect {
            effect_type: EffectType::Grayscale,
            params: EffectParams::Grayscale,
        };
        let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], chunk[1]);
            assert_eq!(chunk[1], chunk[2]);
        }
    }

    #[test]
    fn engine_apply_single_rejects_invalid() {
        let engine = EffectsEngine::new();
        let ctx = EffectContext::new(10, 10);
        let pixels = solid_frame(10, 10, [100, 100, 100, 255]);
        let effect = Effect {
            effect_type: EffectType::Brightness,
            params: EffectParams::Brightness(BrightnessParams { factor: f64::NAN }),
        };
        assert!(engine.apply_single(&pixels, &ctx, &effect).is_err());
    }

    // ------------------------------------------------------------------
    // Apply single with context tests
    // ------------------------------------------------------------------

    #[test]
    fn engine_apply_single_with_context_crop() {
        let engine = EffectsEngine::new();
        let ctx = EffectContext::new(10, 10);
        let pixels = solid_frame(10, 10, [100, 100, 100, 255]);
        let effect = Effect {
            effect_type: EffectType::Crop,
            params: EffectParams::Crop(CropParams {
                x: 0,
                y: 0,
                width: 5,
                height: 5,
            }),
        };
        let (result, new_ctx) = engine
            .apply_single_with_context(&pixels, &ctx, &effect)
            .unwrap();
        assert_eq!(new_ctx.width(), 5);
        assert_eq!(new_ctx.height(), 5);
        assert_eq!(result.len(), 5 * 5 * 4);
    }

    #[test]
    fn engine_apply_single_with_context_brightness() {
        let engine = EffectsEngine::new();
        let ctx = EffectContext::new(10, 10);
        let pixels = solid_frame(10, 10, [100, 100, 100, 255]);
        let effect = Effect {
            effect_type: EffectType::Brightness,
            params: EffectParams::Brightness(BrightnessParams { factor: 2.0 }),
        };
        let (result, new_ctx) = engine
            .apply_single_with_context(&pixels, &ctx, &effect)
            .unwrap();
        assert_eq!(new_ctx.width(), 10);
        assert_eq!(new_ctx.height(), 10);
        assert_eq!(result.len(), pixels.len());
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], 200);
        }
    }

    // ------------------------------------------------------------------
    // Apply pipeline tests
    // ------------------------------------------------------------------

    #[test]
    fn engine_apply_pipeline_empty() {
        let engine = EffectsEngine::new();
        let ctx = EffectContext::new(10, 10);
        let pixels = solid_frame(10, 10, [128, 128, 128, 255]);
        let result = engine.apply_pipeline(&pixels, &ctx, &[]).unwrap();
        assert_eq!(result, pixels);
    }

    #[test]
    fn engine_apply_pipeline_chained() {
        let engine = EffectsEngine::new();
        let ctx = EffectContext::new(10, 10);
        let pixels = solid_frame(10, 10, [100, 100, 100, 255]);
        let effects = vec![
            Effect {
                effect_type: EffectType::Brightness,
                params: EffectParams::Brightness(BrightnessParams { factor: 2.0 }),
            },
            Effect {
                effect_type: EffectType::Grayscale,
                params: EffectParams::Grayscale,
            },
        ];
        let result = engine.apply_pipeline(&pixels, &ctx, &effects).unwrap();
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], chunk[1]);
            assert_eq!(chunk[1], chunk[2]);
        }
    }

    #[test]
    fn engine_apply_pipeline_rejects_invalid() {
        let engine = EffectsEngine::new();
        let ctx = EffectContext::new(10, 10);
        let pixels = solid_frame(10, 10, [100, 100, 100, 255]);
        let effects = vec![Effect {
            effect_type: EffectType::Gamma,
            params: EffectParams::Gamma(GammaParams { gamma: 0.0 }),
        }];
        assert!(engine.apply_pipeline(&pixels, &ctx, &effects).is_err());
    }

    // ------------------------------------------------------------------
    // Apply pipeline with context tests
    // ------------------------------------------------------------------

    #[test]
    fn engine_apply_pipeline_with_context_crop_then_brightness() {
        let engine = EffectsEngine::new();
        let ctx = EffectContext::new(10, 10);
        let pixels = solid_frame(10, 10, [100, 100, 100, 255]);
        let effects = vec![
            Effect {
                effect_type: EffectType::Crop,
                params: EffectParams::Crop(CropParams {
                    x: 0,
                    y: 0,
                    width: 5,
                    height: 5,
                }),
            },
            Effect {
                effect_type: EffectType::Brightness,
                params: EffectParams::Brightness(BrightnessParams { factor: 2.0 }),
            },
        ];
        let (result, new_ctx) = engine
            .apply_pipeline_with_context(&pixels, &ctx, &effects)
            .unwrap();
        assert_eq!(new_ctx.width(), 5);
        assert_eq!(new_ctx.height(), 5);
        assert_eq!(result.len(), 5 * 5 * 4);
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], 200);
        }
    }

    // ------------------------------------------------------------------
    // Determinism tests
    // ------------------------------------------------------------------

    #[test]
    fn engine_deterministic() {
        let engine = EffectsEngine::new();
        let ctx = EffectContext::new(16, 16);
        let pixels = solid_frame(16, 16, [128, 100, 80, 200]);
        let effects = vec![
            Effect {
                effect_type: EffectType::Brightness,
                params: EffectParams::Brightness(BrightnessParams { factor: 1.5 }),
            },
            Effect {
                effect_type: EffectType::Contrast,
                params: EffectParams::Contrast(ContrastParams { factor: 1.2 }),
            },
            Effect {
                effect_type: EffectType::Sepia,
                params: EffectParams::Sepia,
            },
        ];
        let r1 = engine.apply_pipeline(&pixels, &ctx, &effects).unwrap();
        let r2 = engine.apply_pipeline(&pixels, &ctx, &effects).unwrap();
        assert_eq!(r1, r2);
    }

    #[test]
    fn engine_10_runs_identical() {
        let engine = EffectsEngine::new();
        let ctx = EffectContext::new(8, 8);
        let pixels = solid_frame(8, 8, [128, 100, 80, 200]);
        let effects = vec![
            Effect {
                effect_type: EffectType::GaussianBlur,
                params: EffectParams::GaussianBlur(BlurParams {
                    radius: 2.0,
                    blur_type: BlurType::Gaussian,
                }),
            },
            Effect {
                effect_type: EffectType::Invert,
                params: EffectParams::Invert,
            },
        ];
        let baseline = engine.apply_pipeline(&pixels, &ctx, &effects).unwrap();
        for i in 0..10 {
            assert_eq!(
                engine.apply_pipeline(&pixels, &ctx, &effects).unwrap(),
                baseline,
                "run {i} differs"
            );
        }
    }

    // ------------------------------------------------------------------
    // Empty / edge case tests
    // ------------------------------------------------------------------

    #[test]
    fn engine_apply_single_empty_frame() {
        let engine = EffectsEngine::new();
        let ctx = EffectContext::new(0, 0);
        let effect = Effect {
            effect_type: EffectType::Brightness,
            params: EffectParams::Brightness(BrightnessParams { factor: 1.5 }),
        };
        let result = engine.apply_single(&[], &ctx, &effect).unwrap();
        assert!(result.is_empty());
    }

    #[test]
    fn engine_apply_single_1x1_frame() {
        let engine = EffectsEngine::new();
        let ctx = EffectContext::new(1, 1);
        let pixels = vec![100, 150, 200, 255];
        let effect = Effect {
            effect_type: EffectType::Brightness,
            params: EffectParams::Brightness(BrightnessParams { factor: 2.0 }),
        };
        let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
        assert_eq!(result[0], 200);
        assert_eq!(result[1], 255); // clamped
        assert_eq!(result[2], 255); // clamped
        assert_eq!(result[3], 255); // alpha unchanged
    }
}
