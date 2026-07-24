//! # renderer-effects
//!
//! Visual effects engine for the DocShort renderer pipeline.
//!
//! This crate provides 16 image effects (brightness, contrast,
//! saturation, gamma, opacity, Gaussian blur, box blur, drop
//! shadow, glow, color overlay, tint, border, crop, grayscale,
//! invert, sepia), a pipeline executor, parameter validation,
//! and deterministic pixel-level processing.
//!
//! # Architecture
//!
//! - **No globals, no hidden state, no randomness** — all
//!   functions are pure and deterministic.
//! - **No `unsafe`, no `unwrap()` in production code** — every
//!   error path is explicit.
//! - **No external network calls, no async, no tokio** — the
//!   crate is synchronous and self-contained.
//!
//! # Quick Start
//!
//! ```rust
//! use renderer_effects::context::EffectContext;
//! use renderer_effects::effect::{
//!     Effect, EffectParams, EffectType, BrightnessParams,
//! };
//! use renderer_effects::EffectsEngine;
//!
//! // Create an engine
//! let engine = EffectsEngine::new();
//!
//! // Build a single effect
//! let effect = Effect {
//!     effect_type: EffectType::Brightness,
//!     params: EffectParams::Brightness(BrightnessParams {
//!         factor: 1.5,
//!     }),
//! };
//!
//! // Apply to a frame
//! let ctx = EffectContext::new(100, 100);
//! let pixels = vec![128u8; 100 * 100 * 4];
//! let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
//! assert_eq!(result.len(), pixels.len());
//! ```

pub mod blur;
pub mod border;
pub mod color;
pub mod context;
pub mod crop;
pub mod effect;
pub mod error;
pub mod glow;
pub mod opacity;
pub mod pipeline;
pub mod shadow;
pub mod validator;

// Re-export key types at crate root for convenience.
pub use context::EffectContext;
pub use effect::{Effect, EffectParams, EffectType};
pub use error::EffectError;
pub use pipeline::EffectsPipeline;
pub use validator::EffectValidator;

/// The effects engine — primary entry point.
///
/// An `EffectsEngine` provides a high-level API for applying
/// effects to RGBA pixel buffers. It wraps validation and
/// pipeline execution into a single interface.
///
/// The engine is stateless and cheaply clonable.
///
/// # Examples
///
/// ```rust
/// use renderer_effects::EffectsEngine;
/// use renderer_effects::context::EffectContext;
/// use renderer_effects::effect::{
///     Effect, EffectParams, EffectType, BrightnessParams,
/// };
///
/// let engine = EffectsEngine::new();
/// let ctx = EffectContext::new(64, 64);
/// let pixels = vec![100u8; 64 * 64 * 4];
///
/// let effect = Effect {
///     effect_type: EffectType::Brightness,
///     params: EffectParams::Brightness(BrightnessParams {
///         factor: 2.0,
///     }),
/// };
///
/// let result = engine.apply_single(&pixels, &ctx, &effect).unwrap();
/// // Each RGB channel scaled by 2.0, clamped to 255
/// for chunk in result.chunks_exact(4) {
///     assert_eq!(chunk[0], 200);  // 100 * 2.0 = 200
///     assert_eq!(chunk[3], 100);  // alpha unchanged
/// }
/// ```
#[derive(Debug, Clone, Copy, Default)]
pub struct EffectsEngine;

impl EffectsEngine {
    /// Creates a new effects engine.
    pub fn new() -> Self {
        Self
    }

    /// Validates a single effect against the given frame context.
    pub fn validate(&self, effect: &Effect, ctx: &EffectContext) -> Result<(), EffectError> {
        EffectValidator::validate_effect(effect, ctx)
    }

    /// Validates a pipeline of effects.
    pub fn validate_pipeline(
        &self,
        effects: &[Effect],
        ctx: &EffectContext,
    ) -> Result<(), EffectError> {
        EffectValidator::validate_pipeline(effects, ctx)
    }

    /// Applies a single effect to the pixel buffer.
    ///
    /// Validates parameters before execution.
    ///
    /// # Errors
    ///
    /// Returns [`EffectError`] if validation fails or the effect
    /// encounters an internal error.
    pub fn apply_single(
        &self,
        pixels: &[u8],
        ctx: &EffectContext,
        effect: &Effect,
    ) -> Result<Vec<u8>, EffectError> {
        self.validate(effect, ctx)?;
        let pipeline = EffectsPipeline::new(vec![effect.clone()]);
        pipeline.apply(pixels, ctx)
    }

    /// Applies a single effect and returns the new context dimensions.
    ///
    /// This is needed for dimension-changing effects (crop).
    pub fn apply_single_with_context(
        &self,
        pixels: &[u8],
        ctx: &EffectContext,
        effect: &Effect,
    ) -> Result<(Vec<u8>, EffectContext), EffectError> {
        self.validate(effect, ctx)?;
        let pipeline = EffectsPipeline::new(vec![effect.clone()]);
        pipeline.apply_with_context(pixels, ctx)
    }

    /// Applies an ordered pipeline of effects.
    ///
    /// Validates all effects before execution.
    pub fn apply_pipeline(
        &self,
        pixels: &[u8],
        ctx: &EffectContext,
        effects: &[Effect],
    ) -> Result<Vec<u8>, EffectError> {
        self.validate_pipeline(effects, ctx)?;
        let pipeline = EffectsPipeline::new(effects.to_vec());
        pipeline.apply(pixels, ctx)
    }

    /// Applies an ordered pipeline with context tracking.
    ///
    /// Returns the processed pixels and the final context.
    pub fn apply_pipeline_with_context(
        &self,
        pixels: &[u8],
        ctx: &EffectContext,
        effects: &[Effect],
    ) -> Result<(Vec<u8>, EffectContext), EffectError> {
        self.validate_pipeline(effects, ctx)?;
        let pipeline = EffectsPipeline::new(effects.to_vec());
        pipeline.apply_with_context(pixels, ctx)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::effect::*;

    fn solid_frame(w: u32, h: u32, color: [u8; 4]) -> Vec<u8> {
        let mut pixels = vec![0u8; (w * h * 4) as usize];
        for chunk in pixels.chunks_exact_mut(4) {
            chunk.copy_from_slice(&color);
        }
        pixels
    }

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

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("lib.rs");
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
                "lib.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("lib.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "lib.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_lib_module() {
        let source = include_str!("lib.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "lib.rs must not contain unsafe in production code"
        );
    }
}
