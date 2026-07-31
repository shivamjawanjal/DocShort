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

pub mod aitl;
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

#[cfg(test)]
pub mod tests;

// Re-export key types at crate root for convenience.
pub use aitl::from_aitl;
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
