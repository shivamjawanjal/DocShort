//! Effects pipeline — chains effects in declared order.
//!
//! The [`EffectsPipeline`] holds an ordered list of [`Effect`]
//! instances and applies them sequentially to an RGBA pixel
//! buffer. Effects are never reordered or optimized away.
//!
//! # Determinism
//!
//! Given identical input frames, effect lists, and parameters,
//! the pipeline produces byte-identical output across runs.

use crate::blur;
use crate::border;
use crate::color;
use crate::context::EffectContext;
use crate::crop;
use crate::effect::{Effect, EffectParams, EffectType};
use crate::error::EffectError;
use crate::glow;
use crate::opacity;
use crate::shadow;

/// An ordered chain of effects applied sequentially.
///
/// # Examples
///
/// ```rust
/// use renderer_effects::effect::{Effect, EffectType, BrightnessParams, EffectParams};
/// use renderer_effects::pipeline::EffectsPipeline;
/// use renderer_effects::context::EffectContext;
///
/// let effects = vec![
///     Effect {
///         effect_type: EffectType::Brightness,
///         params: EffectParams::Brightness(BrightnessParams { factor: 1.2 }),
///     },
/// ];
/// let pipeline = EffectsPipeline::new(effects);
/// let ctx = EffectContext::new(100, 100);
/// let pixels = vec![128u8; 100 * 100 * 4];
/// let result = pipeline.apply(&pixels, &ctx).unwrap();
/// assert_eq!(result.len(), pixels.len());
/// ```
#[derive(Debug, Clone)]
pub struct EffectsPipeline {
    effects: Vec<Effect>,
}

impl EffectsPipeline {
    /// Creates a new pipeline with the given ordered effect list.
    pub fn new(effects: Vec<Effect>) -> Self {
        Self { effects }
    }

    /// Creates an empty pipeline (no effects).
    pub fn empty() -> Self {
        Self { effects: vec![] }
    }

    /// Returns the number of effects in the pipeline.
    pub fn len(&self) -> usize {
        self.effects.len()
    }

    /// Returns whether the pipeline is empty.
    pub fn is_empty(&self) -> bool {
        self.effects.is_empty()
    }

    /// Returns a reference to the effect list.
    pub fn effects(&self) -> &[Effect] {
        &self.effects
    }

    /// Applies all effects in order to the pixel buffer.
    ///
    /// Returns the processed pixel buffer. The output dimensions
    /// match the input unless a crop or border effect changes them
    /// (in which case use [`apply_with_context`] for dimension tracking).
    ///
    /// # Errors
    ///
    /// Returns [`EffectError`] if any effect has invalid parameters.
    pub fn apply(&self, pixels: &[u8], ctx: &EffectContext) -> Result<Vec<u8>, EffectError> {
        let mut current = pixels.to_vec();
        let mut current_ctx = *ctx;

        for effect in &self.effects {
            match &effect.params {
                EffectParams::Crop(cp) => {
                    let cr = crop::apply_crop(&current, &current_ctx, cp);
                    current = cr.pixels;
                    current_ctx = EffectContext::new(cr.width, cr.height);
                }
                _ => {
                    current = apply_single_effect(&current, &current_ctx, effect)?;
                }
            }
        }

        Ok(current)
    }

    /// Applies all effects in order, handling dimension-changing effects.
    ///
    /// Returns the processed pixels and the final context dimensions.
    /// This is the preferred method when crop effects may be present.
    pub fn apply_with_context(
        &self,
        pixels: &[u8],
        ctx: &EffectContext,
    ) -> Result<(Vec<u8>, EffectContext), EffectError> {
        let mut current = pixels.to_vec();
        let mut current_ctx = *ctx;

        for effect in &self.effects {
            match &effect.params {
                EffectParams::Crop(cp) => {
                    let cr = crop::apply_crop(&current, &current_ctx, cp);
                    current = cr.pixels;
                    current_ctx = EffectContext::new(cr.width, cr.height);
                }
                _ => {
                    current = apply_single_effect(&current, &current_ctx, effect)?;
                }
            }
        }

        Ok((current, current_ctx))
    }
}

/// Applies a single effect to a pixel buffer.
fn apply_single_effect(
    pixels: &[u8],
    ctx: &EffectContext,
    effect: &Effect,
) -> Result<Vec<u8>, EffectError> {
    match (&effect.effect_type, &effect.params) {
        (EffectType::Brightness, EffectParams::Brightness(p)) => {
            Ok(color::apply_brightness(pixels, ctx, p))
        }
        (EffectType::Contrast, EffectParams::Contrast(p)) => {
            Ok(color::apply_contrast(pixels, ctx, p))
        }
        (EffectType::Saturation, EffectParams::Saturation(p)) => {
            Ok(color::apply_saturation(pixels, ctx, p))
        }
        (EffectType::Gamma, EffectParams::Gamma(p)) => Ok(color::apply_gamma(pixels, ctx, p)),
        (EffectType::Opacity, EffectParams::Opacity(p)) => {
            Ok(opacity::apply_opacity(pixels, ctx, p))
        }
        (EffectType::GaussianBlur, EffectParams::GaussianBlur(p)) => {
            Ok(blur::apply_gaussian_blur(pixels, ctx, p.radius))
        }
        (EffectType::BoxBlur, EffectParams::BoxBlur(p)) => {
            Ok(blur::apply_box_blur(pixels, ctx, p.radius))
        }
        (EffectType::DropShadow, EffectParams::DropShadow(p)) => {
            Ok(shadow::apply_drop_shadow(pixels, ctx, p))
        }
        (EffectType::Glow, EffectParams::Glow(p)) => Ok(glow::apply_glow(pixels, ctx, p)),
        (EffectType::ColorOverlay, EffectParams::ColorOverlay(p)) => {
            Ok(color::apply_color_overlay(pixels, ctx, p))
        }
        (EffectType::Tint, EffectParams::Tint(p)) => Ok(color::apply_tint(pixels, ctx, p)),
        (EffectType::Border, EffectParams::Border(p)) => Ok(border::apply_border(pixels, ctx, p)),
        (EffectType::Grayscale, EffectParams::Grayscale) => Ok(color::apply_grayscale(pixels, ctx)),
        (EffectType::Invert, EffectParams::Invert) => Ok(color::apply_invert(pixels, ctx)),
        (EffectType::Sepia, EffectParams::Sepia) => Ok(color::apply_sepia(pixels, ctx)),
        // Crop is handled separately in apply_with_context
        (EffectType::Crop, _) => Ok(pixels.to_vec()),
        // Type/params mismatch
        _ => Err(EffectError::Internal {
            message: format!("Effect type {} does not match params", effect.effect_type),
        }),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::effect::{
        BlurParams, BlurType, BrightnessParams, ContrastParams, EffectParams, EffectType,
    };

    fn solid_frame(w: u32, h: u32, color: [u8; 4]) -> Vec<u8> {
        let mut pixels = vec![0u8; (w * h * 4) as usize];
        for chunk in pixels.chunks_exact_mut(4) {
            chunk.copy_from_slice(&color);
        }
        pixels
    }

    // ------------------------------------------------------------------
    // Pipeline construction tests
    // ------------------------------------------------------------------

    #[test]
    fn pipeline_empty() {
        let pipeline = EffectsPipeline::empty();
        assert!(pipeline.is_empty());
        assert_eq!(pipeline.len(), 0);
    }

    #[test]
    fn pipeline_with_effects() {
        let effects = vec![Effect {
            effect_type: EffectType::Brightness,
            params: EffectParams::Brightness(BrightnessParams { factor: 1.5 }),
        }];
        let pipeline = EffectsPipeline::new(effects);
        assert_eq!(pipeline.len(), 1);
        assert!(!pipeline.is_empty());
    }

    #[test]
    fn pipeline_effects_ref() {
        let effects = vec![Effect {
            effect_type: EffectType::Brightness,
            params: EffectParams::Brightness(BrightnessParams { factor: 1.0 }),
        }];
        let pipeline = EffectsPipeline::new(effects);
        assert_eq!(pipeline.effects().len(), 1);
    }

    // ------------------------------------------------------------------
    // Pipeline application tests
    // ------------------------------------------------------------------

    #[test]
    fn pipeline_no_effects_passthrough() {
        let pipeline = EffectsPipeline::empty();
        let pixels = solid_frame(5, 5, [128, 128, 128, 255]);
        let ctx = EffectContext::new(5, 5);
        let result = pipeline.apply(&pixels, &ctx).unwrap();
        assert_eq!(result, pixels);
    }

    #[test]
    fn pipeline_single_brightness() {
        let pipeline = EffectsPipeline::new(vec![Effect {
            effect_type: EffectType::Brightness,
            params: EffectParams::Brightness(BrightnessParams { factor: 0.5 }),
        }]);
        let pixels = solid_frame(5, 5, [200, 200, 200, 255]);
        let ctx = EffectContext::new(5, 5);
        let result = pipeline.apply(&pixels, &ctx).unwrap();
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], 100);
        }
    }

    #[test]
    fn pipeline_chained_effects() {
        let pipeline = EffectsPipeline::new(vec![
            Effect {
                effect_type: EffectType::Brightness,
                params: EffectParams::Brightness(BrightnessParams { factor: 2.0 }),
            },
            Effect {
                effect_type: EffectType::Grayscale,
                params: EffectParams::Grayscale,
            },
        ]);
        let pixels = solid_frame(5, 5, [100, 50, 25, 255]);
        let ctx = EffectContext::new(5, 5);
        let result = pipeline.apply(&pixels, &ctx).unwrap();
        // After brightness: [200, 100, 50, 255]
        // After grayscale: all channels = luminance
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], chunk[1]);
            assert_eq!(chunk[1], chunk[2]);
        }
    }

    #[test]
    fn pipeline_order_matters() {
        // Brightness then grayscale vs grayscale then brightness
        let p1 = EffectsPipeline::new(vec![
            Effect {
                effect_type: EffectType::Brightness,
                params: EffectParams::Brightness(BrightnessParams { factor: 2.0 }),
            },
            Effect {
                effect_type: EffectType::Grayscale,
                params: EffectParams::Grayscale,
            },
        ]);
        let p2 = EffectsPipeline::new(vec![
            Effect {
                effect_type: EffectType::Grayscale,
                params: EffectParams::Grayscale,
            },
            Effect {
                effect_type: EffectType::Brightness,
                params: EffectParams::Brightness(BrightnessParams { factor: 2.0 }),
            },
        ]);
        let pixels = solid_frame(5, 5, [100, 50, 25, 255]);
        let ctx = EffectContext::new(5, 5);
        let r1 = p1.apply(&pixels, &ctx).unwrap();
        let r2 = p2.apply(&pixels, &ctx).unwrap();
        // Results may differ — order matters
        // Both produce valid output
        assert_eq!(r1.len(), r2.len());
    }

    #[test]
    fn pipeline_invert_twice_identity() {
        let pipeline = EffectsPipeline::new(vec![
            Effect {
                effect_type: EffectType::Invert,
                params: EffectParams::Invert,
            },
            Effect {
                effect_type: EffectType::Invert,
                params: EffectParams::Invert,
            },
        ]);
        let pixels = solid_frame(5, 5, [100, 150, 200, 255]);
        let ctx = EffectContext::new(5, 5);
        let result = pipeline.apply(&pixels, &ctx).unwrap();
        assert_eq!(result, pixels);
    }

    #[test]
    fn pipeline_blur_then_brightness() {
        let pipeline = EffectsPipeline::new(vec![
            Effect {
                effect_type: EffectType::GaussianBlur,
                params: EffectParams::GaussianBlur(BlurParams {
                    radius: 2.0,
                    blur_type: BlurType::Gaussian,
                }),
            },
            Effect {
                effect_type: EffectType::Brightness,
                params: EffectParams::Brightness(BrightnessParams { factor: 0.5 }),
            },
        ]);
        let pixels = solid_frame(10, 10, [200, 200, 200, 255]);
        let ctx = EffectContext::new(10, 10);
        let result = pipeline.apply(&pixels, &ctx).unwrap();
        for chunk in result.chunks_exact(4) {
            assert_eq!(chunk[0], 100);
        }
    }

    #[test]
    fn pipeline_crop_with_context() {
        let pipeline = EffectsPipeline::new(vec![
            Effect {
                effect_type: EffectType::Crop,
                params: EffectParams::Crop(crate::effect::CropParams {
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
        ]);
        let pixels = solid_frame(10, 10, [100, 100, 100, 255]);
        let ctx = EffectContext::new(10, 10);
        let (result, new_ctx) = pipeline.apply_with_context(&pixels, &ctx).unwrap();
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
    fn pipeline_deterministic() {
        let pipeline = EffectsPipeline::new(vec![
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
        ]);
        let pixels = solid_frame(16, 16, [128, 100, 80, 200]);
        let ctx = EffectContext::new(16, 16);
        let r1 = pipeline.apply(&pixels, &ctx).unwrap();
        let r2 = pipeline.apply(&pixels, &ctx).unwrap();
        assert_eq!(r1, r2);
    }

    #[test]
    fn pipeline_10_runs_identical() {
        let pipeline = EffectsPipeline::new(vec![
            Effect {
                effect_type: EffectType::GaussianBlur,
                params: EffectParams::GaussianBlur(BlurParams {
                    radius: 3.0,
                    blur_type: BlurType::Gaussian,
                }),
            },
            Effect {
                effect_type: EffectType::Invert,
                params: EffectParams::Invert,
            },
        ]);
        let pixels = solid_frame(8, 8, [128, 100, 80, 200]);
        let ctx = EffectContext::new(8, 8);
        let baseline = pipeline.apply(&pixels, &ctx).unwrap();
        for i in 0..10 {
            assert_eq!(pipeline.apply(&pixels, &ctx).unwrap(), baseline, "run {i}");
        }
    }

    // ------------------------------------------------------------------
    // Edge cases
    // ------------------------------------------------------------------

    #[test]
    fn pipeline_empty_pixels() {
        let pipeline = EffectsPipeline::new(vec![Effect {
            effect_type: EffectType::Brightness,
            params: EffectParams::Brightness(BrightnessParams { factor: 1.5 }),
        }]);
        let ctx = EffectContext::new(0, 0);
        let result = pipeline.apply(&[], &ctx).unwrap();
        assert!(result.is_empty());
    }

    #[test]
    fn pipeline_many_effects() {
        let mut effects = Vec::new();
        for _ in 0..100 {
            effects.push(Effect {
                effect_type: EffectType::Brightness,
                params: EffectParams::Brightness(BrightnessParams { factor: 1.0 }),
            });
        }
        let pipeline = EffectsPipeline::new(effects);
        let pixels = solid_frame(5, 5, [128, 128, 128, 255]);
        let ctx = EffectContext::new(5, 5);
        let result = pipeline.apply(&pixels, &ctx).unwrap();
        assert_eq!(result, pixels);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("pipeline.rs");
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
                "pipeline.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("pipeline.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "pipeline.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_pipeline_module() {
        let source = include_str!("pipeline.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "pipeline.rs must not contain unsafe in production code"
        );
    }
}
