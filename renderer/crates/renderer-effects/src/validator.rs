//! Effect parameter validation.
//!
//! The [`EffectValidator`] provides stateless validation of effect
//! parameters before they are applied to a pipeline. Validation
//! checks parameter ranges, required fields, and dimensional
//! constraints.
//!
//! # Design
//!
//! All validation methods are pure functions that return `Result`.
//! No side effects, no mutable state.

use crate::context::EffectContext;
use crate::effect::{
    BlurType, BorderParams, ColorOverlayParams, CropParams, DropShadowParams, Effect, EffectParams,
    EffectType, GlowParams, TintParams,
};
use crate::error::EffectError;

/// Stateless validator for effect parameters.
///
/// # Examples
///
/// ```rust
/// use renderer_effects::validator::EffectValidator;
/// use renderer_effects::effect::{
///     Effect, EffectType, EffectParams, BrightnessParams,
/// };
///
/// let effect = Effect {
///     effect_type: EffectType::Brightness,
///     params: EffectParams::Brightness(BrightnessParams { factor: 1.5 }),
/// };
/// let ctx = renderer_effects::context::EffectContext::new(1920, 1080);
/// assert!(EffectValidator::validate_effect(&effect, &ctx).is_ok());
/// ```
#[derive(Debug, Clone, Copy, Default)]
pub struct EffectValidator;

impl EffectValidator {
    /// Validates a complete effect (type + params) against a context.
    pub fn validate_effect(effect: &Effect, ctx: &EffectContext) -> Result<(), EffectError> {
        Self::validate_params(effect.effect_type, &effect.params, ctx)
    }

    /// Validates effect parameters for a given effect type and context.
    pub fn validate_params(
        effect_type: EffectType,
        params: &EffectParams,
        ctx: &EffectContext,
    ) -> Result<(), EffectError> {
        // First check the effect type / params variant match
        match (effect_type, params) {
            // --- Matching pairs: validate parameters ---
            (EffectType::Brightness, EffectParams::Brightness(p)) => Self::validate_brightness(p),
            (EffectType::Contrast, EffectParams::Contrast(p)) => Self::validate_contrast(p),
            (EffectType::Saturation, EffectParams::Saturation(p)) => Self::validate_saturation(p),
            (EffectType::Gamma, EffectParams::Gamma(p)) => Self::validate_gamma(p),
            (EffectType::Opacity, EffectParams::Opacity(p)) => Self::validate_opacity(p),
            (EffectType::GaussianBlur, EffectParams::GaussianBlur(p)) => {
                Self::validate_blur(p, ctx)
            }
            (EffectType::BoxBlur, EffectParams::BoxBlur(p)) => Self::validate_blur(p, ctx),
            (EffectType::DropShadow, EffectParams::DropShadow(p)) => {
                Self::validate_drop_shadow(p, ctx)
            }
            (EffectType::Glow, EffectParams::Glow(p)) => Self::validate_glow(p, ctx),
            (EffectType::ColorOverlay, EffectParams::ColorOverlay(p)) => {
                Self::validate_color_overlay(p)
            }
            (EffectType::Tint, EffectParams::Tint(p)) => Self::validate_tint(p),
            (EffectType::Border, EffectParams::Border(p)) => Self::validate_border(p, ctx),
            (EffectType::Crop, EffectParams::Crop(p)) => Self::validate_crop(p, ctx),
            (EffectType::Grayscale, EffectParams::Grayscale) => Ok(()),
            (EffectType::Invert, EffectParams::Invert) => Ok(()),
            (EffectType::Sepia, EffectParams::Sepia) => Ok(()),

            // --- Mismatched type/params ---
            _ => Err(EffectError::Internal {
                message: format!("Effect type {} does not match params variant", effect_type),
            }),
        }
    }

    /// Validates a pipeline of effects against a context.
    pub fn validate_pipeline(effects: &[Effect], ctx: &EffectContext) -> Result<(), EffectError> {
        for effect in effects {
            Self::validate_effect(effect, ctx)?;
        }
        Ok(())
    }

    // ---------------------------------------------------------------
    // Individual effect validators
    // ---------------------------------------------------------------

    /// Validates brightness parameters.
    fn validate_brightness(p: &crate::effect::BrightnessParams) -> Result<(), EffectError> {
        if !p.factor.is_finite() {
            return Err(EffectError::InvalidParameter {
                message: "brightness factor must be finite".into(),
                effect_name: "Brightness".into(),
                param_name: "factor".into(),
            });
        }
        if p.factor < 0.0 {
            return Err(EffectError::InvalidParameter {
                message: "brightness factor must be >= 0.0".into(),
                effect_name: "Brightness".into(),
                param_name: "factor".into(),
            });
        }
        Ok(())
    }

    /// Validates contrast parameters.
    fn validate_contrast(p: &crate::effect::ContrastParams) -> Result<(), EffectError> {
        if !p.factor.is_finite() {
            return Err(EffectError::InvalidParameter {
                message: "contrast factor must be finite".into(),
                effect_name: "Contrast".into(),
                param_name: "factor".into(),
            });
        }
        if p.factor < 0.0 {
            return Err(EffectError::InvalidParameter {
                message: "contrast factor must be >= 0.0".into(),
                effect_name: "Contrast".into(),
                param_name: "factor".into(),
            });
        }
        Ok(())
    }

    /// Validates saturation parameters.
    fn validate_saturation(p: &crate::effect::SaturationParams) -> Result<(), EffectError> {
        if !p.factor.is_finite() {
            return Err(EffectError::InvalidParameter {
                message: "saturation factor must be finite".into(),
                effect_name: "Saturation".into(),
                param_name: "factor".into(),
            });
        }
        if p.factor < 0.0 {
            return Err(EffectError::InvalidParameter {
                message: "saturation factor must be >= 0.0".into(),
                effect_name: "Saturation".into(),
                param_name: "factor".into(),
            });
        }
        Ok(())
    }

    /// Validates gamma parameters.
    fn validate_gamma(p: &crate::effect::GammaParams) -> Result<(), EffectError> {
        if !p.gamma.is_finite() {
            return Err(EffectError::InvalidParameter {
                message: "gamma must be finite".into(),
                effect_name: "Gamma".into(),
                param_name: "gamma".into(),
            });
        }
        if p.gamma <= 0.0 {
            return Err(EffectError::InvalidParameter {
                message: "gamma must be > 0.0".into(),
                effect_name: "Gamma".into(),
                param_name: "gamma".into(),
            });
        }
        Ok(())
    }

    /// Validates opacity parameters.
    fn validate_opacity(p: &crate::effect::OpacityParams) -> Result<(), EffectError> {
        if !p.factor.is_finite() {
            return Err(EffectError::InvalidParameter {
                message: "opacity factor must be finite".into(),
                effect_name: "Opacity".into(),
                param_name: "factor".into(),
            });
        }
        if !(0.0..=1.0).contains(&p.factor) {
            return Err(EffectError::InvalidParameter {
                message: "opacity factor must be in [0.0, 1.0]".into(),
                effect_name: "Opacity".into(),
                param_name: "factor".into(),
            });
        }
        Ok(())
    }

    /// Validates blur parameters.
    fn validate_blur(
        p: &crate::effect::BlurParams,
        _ctx: &EffectContext,
    ) -> Result<(), EffectError> {
        if !p.radius.is_finite() {
            return Err(EffectError::InvalidParameter {
                message: "blur radius must be finite".into(),
                effect_name: match p.blur_type {
                    BlurType::Gaussian => "GaussianBlur",
                    BlurType::Box => "BoxBlur",
                }
                .into(),
                param_name: "radius".into(),
            });
        }
        if p.radius <= 0.0 {
            return Err(EffectError::InvalidParameter {
                message: "blur radius must be > 0.0".into(),
                effect_name: match p.blur_type {
                    BlurType::Gaussian => "GaussianBlur",
                    BlurType::Box => "BoxBlur",
                }
                .into(),
                param_name: "radius".into(),
            });
        }
        Ok(())
    }

    /// Validates drop shadow parameters.
    fn validate_drop_shadow(p: &DropShadowParams, ctx: &EffectContext) -> Result<(), EffectError> {
        // Check offset validity
        if !p.offset_x.is_finite() || !p.offset_y.is_finite() {
            return Err(EffectError::InvalidParameter {
                message: "shadow offsets must be finite".into(),
                effect_name: "DropShadow".into(),
                param_name: "offset_x".into(),
            });
        }
        // Check blur radius
        if !p.blur_radius.is_finite() || p.blur_radius <= 0.0 {
            return Err(EffectError::InvalidParameter {
                message: "shadow blur radius must be finite and > 0.0".into(),
                effect_name: "DropShadow".into(),
                param_name: "blur_radius".into(),
            });
        }
        // Check opacity
        if !p.opacity.is_finite() || !(0.0..=1.0).contains(&p.opacity) {
            return Err(EffectError::InvalidParameter {
                message: "shadow opacity must be finite and in [0.0, 1.0]".into(),
                effect_name: "DropShadow".into(),
                param_name: "opacity".into(),
            });
        }
        // Check frame dimensions
        if ctx.width() == 0 || ctx.height() == 0 {
            return Err(EffectError::InvalidDimensions {
                message: "frame dimensions must be > 0 for drop shadow".into(),
            });
        }
        Ok(())
    }

    /// Validates glow parameters.
    fn validate_glow(p: &GlowParams, ctx: &EffectContext) -> Result<(), EffectError> {
        if !p.radius.is_finite() || p.radius <= 0.0 {
            return Err(EffectError::InvalidParameter {
                message: "glow radius must be finite and > 0.0".into(),
                effect_name: "Glow".into(),
                param_name: "radius".into(),
            });
        }
        if !p.threshold.is_finite() || !(0.0..=1.0).contains(&p.threshold) {
            return Err(EffectError::InvalidParameter {
                message: "glow threshold must be finite and in [0.0, 1.0]".into(),
                effect_name: "Glow".into(),
                param_name: "threshold".into(),
            });
        }
        if !p.intensity.is_finite() || p.intensity < 0.0 {
            return Err(EffectError::InvalidParameter {
                message: "glow intensity must be finite and >= 0.0".into(),
                effect_name: "Glow".into(),
                param_name: "intensity".into(),
            });
        }
        if ctx.width() == 0 || ctx.height() == 0 {
            return Err(EffectError::InvalidDimensions {
                message: "frame dimensions must be > 0 for glow".into(),
            });
        }
        Ok(())
    }

    /// Validates color overlay parameters.
    fn validate_color_overlay(p: &ColorOverlayParams) -> Result<(), EffectError> {
        if !p.opacity.is_finite() || !(0.0..=1.0).contains(&p.opacity) {
            return Err(EffectError::InvalidParameter {
                message: "overlay opacity must be finite and in [0.0, 1.0]".into(),
                effect_name: "ColorOverlay".into(),
                param_name: "opacity".into(),
            });
        }
        Ok(())
    }

    /// Validates tint parameters.
    fn validate_tint(p: &TintParams) -> Result<(), EffectError> {
        if !p.strength.is_finite() || !(0.0..=1.0).contains(&p.strength) {
            return Err(EffectError::InvalidParameter {
                message: "tint strength must be finite and in [0.0, 1.0]".into(),
                effect_name: "Tint".into(),
                param_name: "strength".into(),
            });
        }
        Ok(())
    }

    /// Validates border parameters.
    fn validate_border(_p: &BorderParams, ctx: &EffectContext) -> Result<(), EffectError> {
        if ctx.width() == 0 || ctx.height() == 0 {
            return Err(EffectError::InvalidDimensions {
                message: "frame dimensions must be > 0 for border".into(),
            });
        }
        // Border thickness > frame dimensions is allowed (covers entire frame)
        Ok(())
    }

    /// Validates crop parameters.
    fn validate_crop(p: &CropParams, ctx: &EffectContext) -> Result<(), EffectError> {
        if ctx.width() == 0 || ctx.height() == 0 {
            return Err(EffectError::InvalidDimensions {
                message: "frame dimensions must be > 0 for crop".into(),
            });
        }
        if p.width == 0 || p.height == 0 {
            return Err(EffectError::InvalidParameter {
                message: "crop dimensions must be > 0".into(),
                effect_name: "Crop".into(),
                param_name: "width".into(),
            });
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::effect::*;

    // ------------------------------------------------------------------
    // Brightness validation tests
    // ------------------------------------------------------------------

    #[test]
    fn brightness_valid() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Brightness,
            params: EffectParams::Brightness(BrightnessParams { factor: 1.5 }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_ok());
    }

    #[test]
    fn brightness_zero_valid() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Brightness,
            params: EffectParams::Brightness(BrightnessParams { factor: 0.0 }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_ok());
    }

    #[test]
    fn brightness_negative_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Brightness,
            params: EffectParams::Brightness(BrightnessParams { factor: -1.0 }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    #[test]
    fn brightness_nan_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Brightness,
            params: EffectParams::Brightness(BrightnessParams { factor: f64::NAN }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    #[test]
    fn brightness_infinity_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Brightness,
            params: EffectParams::Brightness(BrightnessParams {
                factor: f64::INFINITY,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    // ------------------------------------------------------------------
    // Contrast validation tests
    // ------------------------------------------------------------------

    #[test]
    fn contrast_valid() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Contrast,
            params: EffectParams::Contrast(ContrastParams { factor: 2.0 }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_ok());
    }

    #[test]
    fn contrast_negative_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Contrast,
            params: EffectParams::Contrast(ContrastParams { factor: -0.5 }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    #[test]
    fn contrast_nan_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Contrast,
            params: EffectParams::Contrast(ContrastParams { factor: f64::NAN }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    // ------------------------------------------------------------------
    // Saturation validation tests
    // ------------------------------------------------------------------

    #[test]
    fn saturation_valid() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Saturation,
            params: EffectParams::Saturation(SaturationParams { factor: 0.5 }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_ok());
    }

    #[test]
    fn saturation_zero_valid() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Saturation,
            params: EffectParams::Saturation(SaturationParams { factor: 0.0 }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_ok());
    }

    #[test]
    fn saturation_negative_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Saturation,
            params: EffectParams::Saturation(SaturationParams { factor: -1.0 }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    // ------------------------------------------------------------------
    // Gamma validation tests
    // ------------------------------------------------------------------

    #[test]
    fn gamma_valid() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Gamma,
            params: EffectParams::Gamma(GammaParams { gamma: 2.2 }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_ok());
    }

    #[test]
    fn gamma_zero_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Gamma,
            params: EffectParams::Gamma(GammaParams { gamma: 0.0 }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    #[test]
    fn gamma_negative_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Gamma,
            params: EffectParams::Gamma(GammaParams { gamma: -1.0 }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    // ------------------------------------------------------------------
    // Opacity validation tests
    // ------------------------------------------------------------------

    #[test]
    fn opacity_valid() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Opacity,
            params: EffectParams::Opacity(OpacityParams { factor: 0.75 }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_ok());
    }

    #[test]
    fn opacity_boundaries_valid() {
        let ctx = EffectContext::new(100, 100);
        let e0 = Effect {
            effect_type: EffectType::Opacity,
            params: EffectParams::Opacity(OpacityParams { factor: 0.0 }),
        };
        let e1 = Effect {
            effect_type: EffectType::Opacity,
            params: EffectParams::Opacity(OpacityParams { factor: 1.0 }),
        };
        assert!(EffectValidator::validate_effect(&e0, &ctx).is_ok());
        assert!(EffectValidator::validate_effect(&e1, &ctx).is_ok());
    }

    #[test]
    fn opacity_above_one_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Opacity,
            params: EffectParams::Opacity(OpacityParams { factor: 1.5 }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    #[test]
    fn opacity_negative_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Opacity,
            params: EffectParams::Opacity(OpacityParams { factor: -0.1 }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    // ------------------------------------------------------------------
    // Blur validation tests
    // ------------------------------------------------------------------

    #[test]
    fn gaussian_blur_valid() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::GaussianBlur,
            params: EffectParams::GaussianBlur(BlurParams {
                radius: 5.0,
                blur_type: BlurType::Gaussian,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_ok());
    }

    #[test]
    fn box_blur_valid() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::BoxBlur,
            params: EffectParams::BoxBlur(BlurParams {
                radius: 3.0,
                blur_type: BlurType::Box,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_ok());
    }

    #[test]
    fn blur_zero_radius_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::GaussianBlur,
            params: EffectParams::GaussianBlur(BlurParams {
                radius: 0.0,
                blur_type: BlurType::Gaussian,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    #[test]
    fn blur_negative_radius_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::BoxBlur,
            params: EffectParams::BoxBlur(BlurParams {
                radius: -3.0,
                blur_type: BlurType::Box,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    #[test]
    fn blur_nan_radius_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::GaussianBlur,
            params: EffectParams::GaussianBlur(BlurParams {
                radius: f64::NAN,
                blur_type: BlurType::Gaussian,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    // ------------------------------------------------------------------
    // Drop shadow validation tests
    // ------------------------------------------------------------------

    #[test]
    fn drop_shadow_valid() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::DropShadow,
            params: EffectParams::DropShadow(DropShadowParams {
                offset_x: 4.0,
                offset_y: 4.0,
                blur_radius: 8.0,
                color: [0, 0, 0],
                opacity: 0.5,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_ok());
    }

    #[test]
    fn drop_shadow_invalid_blur_radius_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::DropShadow,
            params: EffectParams::DropShadow(DropShadowParams {
                offset_x: 4.0,
                offset_y: 4.0,
                blur_radius: 0.0,
                color: [0, 0, 0],
                opacity: 0.5,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    #[test]
    fn drop_shadow_opacity_out_of_range_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::DropShadow,
            params: EffectParams::DropShadow(DropShadowParams {
                offset_x: 4.0,
                offset_y: 4.0,
                blur_radius: 8.0,
                color: [0, 0, 0],
                opacity: 1.5,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    #[test]
    fn drop_shadow_zero_dimensions_rejected() {
        let ctx = EffectContext::new(0, 0);
        let effect = Effect {
            effect_type: EffectType::DropShadow,
            params: EffectParams::DropShadow(DropShadowParams {
                offset_x: 4.0,
                offset_y: 4.0,
                blur_radius: 8.0,
                color: [0, 0, 0],
                opacity: 0.5,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    // ------------------------------------------------------------------
    // Glow validation tests
    // ------------------------------------------------------------------

    #[test]
    fn glow_valid() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Glow,
            params: EffectParams::Glow(GlowParams {
                radius: 10.0,
                threshold: 0.8,
                intensity: 1.5,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_ok());
    }

    #[test]
    fn glow_zero_radius_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Glow,
            params: EffectParams::Glow(GlowParams {
                radius: 0.0,
                threshold: 0.8,
                intensity: 1.0,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    #[test]
    fn glow_threshold_out_of_range_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Glow,
            params: EffectParams::Glow(GlowParams {
                radius: 5.0,
                threshold: 2.0,
                intensity: 1.0,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    #[test]
    fn glow_negative_intensity_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Glow,
            params: EffectParams::Glow(GlowParams {
                radius: 5.0,
                threshold: 0.5,
                intensity: -1.0,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    #[test]
    fn glow_zero_dimensions_rejected() {
        let ctx = EffectContext::new(0, 0);
        let effect = Effect {
            effect_type: EffectType::Glow,
            params: EffectParams::Glow(GlowParams {
                radius: 5.0,
                threshold: 0.5,
                intensity: 1.0,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    // ------------------------------------------------------------------
    // Color overlay validation tests
    // ------------------------------------------------------------------

    #[test]
    fn color_overlay_valid() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::ColorOverlay,
            params: EffectParams::ColorOverlay(ColorOverlayParams {
                color: [255, 0, 0],
                opacity: 0.3,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_ok());
    }

    #[test]
    fn color_overlay_opacity_out_of_range_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::ColorOverlay,
            params: EffectParams::ColorOverlay(ColorOverlayParams {
                color: [255, 0, 0],
                opacity: -0.1,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    #[test]
    fn color_overlay_opacity_nan_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::ColorOverlay,
            params: EffectParams::ColorOverlay(ColorOverlayParams {
                color: [255, 0, 0],
                opacity: f64::NAN,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    // ------------------------------------------------------------------
    // Tint validation tests
    // ------------------------------------------------------------------

    #[test]
    fn tint_valid() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Tint,
            params: EffectParams::Tint(TintParams {
                color: [0, 128, 255],
                strength: 0.5,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_ok());
    }

    #[test]
    fn tint_strength_out_of_range_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Tint,
            params: EffectParams::Tint(TintParams {
                color: [0, 128, 255],
                strength: 1.5,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    // ------------------------------------------------------------------
    // Border validation tests
    // ------------------------------------------------------------------

    #[test]
    fn border_valid() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Border,
            params: EffectParams::Border(BorderParams {
                thickness: 10,
                color: [0, 0, 0, 255],
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_ok());
    }

    #[test]
    fn border_zero_dimensions_rejected() {
        let ctx = EffectContext::new(0, 0);
        let effect = Effect {
            effect_type: EffectType::Border,
            params: EffectParams::Border(BorderParams {
                thickness: 5,
                color: [0, 0, 0, 255],
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    #[test]
    fn border_large_thickness_valid() {
        let ctx = EffectContext::new(10, 10);
        let effect = Effect {
            effect_type: EffectType::Border,
            params: EffectParams::Border(BorderParams {
                thickness: 100,
                color: [0, 0, 0, 255],
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_ok());
    }

    // ------------------------------------------------------------------
    // Crop validation tests
    // ------------------------------------------------------------------

    #[test]
    fn crop_valid() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Crop,
            params: EffectParams::Crop(CropParams {
                x: 10,
                y: 20,
                width: 50,
                height: 50,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_ok());
    }

    #[test]
    fn crop_zero_width_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Crop,
            params: EffectParams::Crop(CropParams {
                x: 0,
                y: 0,
                width: 0,
                height: 50,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    #[test]
    fn crop_zero_height_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Crop,
            params: EffectParams::Crop(CropParams {
                x: 0,
                y: 0,
                width: 50,
                height: 0,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    #[test]
    fn crop_zero_dimensions_frame_rejected() {
        let ctx = EffectContext::new(0, 0);
        let effect = Effect {
            effect_type: EffectType::Crop,
            params: EffectParams::Crop(CropParams {
                x: 0,
                y: 0,
                width: 50,
                height: 50,
            }),
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    // ------------------------------------------------------------------
    // No-parameter effects
    // ------------------------------------------------------------------

    #[test]
    fn grayscale_valid() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Grayscale,
            params: EffectParams::Grayscale,
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_ok());
    }

    #[test]
    fn invert_valid() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Invert,
            params: EffectParams::Invert,
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_ok());
    }

    #[test]
    fn sepia_valid() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Sepia,
            params: EffectParams::Sepia,
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_ok());
    }

    // ------------------------------------------------------------------
    // Type/params mismatch
    // ------------------------------------------------------------------

    #[test]
    fn mismatch_brightness_vs_sepia_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Brightness,
            params: EffectParams::Sepia,
        };
        assert!(EffectValidator::validate_effect(&effect, &ctx).is_err());
    }

    // ------------------------------------------------------------------
    // Pipeline validation
    // ------------------------------------------------------------------

    #[test]
    fn pipeline_valid_empty() {
        let ctx = EffectContext::new(100, 100);
        assert!(EffectValidator::validate_pipeline(&[], &ctx).is_ok());
    }

    #[test]
    fn pipeline_valid_multiple() {
        let ctx = EffectContext::new(100, 100);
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
                effect_type: EffectType::Grayscale,
                params: EffectParams::Grayscale,
            },
        ];
        assert!(EffectValidator::validate_pipeline(&effects, &ctx).is_ok());
    }

    #[test]
    fn pipeline_invalid_one_rejected() {
        let ctx = EffectContext::new(100, 100);
        let effects = vec![
            Effect {
                effect_type: EffectType::Brightness,
                params: EffectParams::Brightness(BrightnessParams { factor: 1.5 }),
            },
            Effect {
                effect_type: EffectType::Brightness,
                params: EffectParams::Brightness(BrightnessParams { factor: -1.0 }),
            },
        ];
        assert!(EffectValidator::validate_pipeline(&effects, &ctx).is_err());
    }

    // ------------------------------------------------------------------
    // Error message tests
    // ------------------------------------------------------------------

    #[test]
    fn error_messages_contain_effect_name() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Brightness,
            params: EffectParams::Brightness(BrightnessParams { factor: -1.0 }),
        };
        let err = EffectValidator::validate_effect(&effect, &ctx).unwrap_err();
        let msg = err.to_string();
        // The message contains the effect name (lowercase "brightness")
        assert!(
            msg.contains("brightness"),
            "error message does not contain 'brightness': {msg}"
        );
    }

    #[test]
    fn error_messages_contain_param_name() {
        let ctx = EffectContext::new(100, 100);
        let effect = Effect {
            effect_type: EffectType::Opacity,
            params: EffectParams::Opacity(OpacityParams { factor: 2.0 }),
        };
        let err = EffectValidator::validate_effect(&effect, &ctx).unwrap_err();
        match err {
            EffectError::InvalidParameter { param_name, .. } => {
                assert_eq!(param_name, "factor");
            }
            _ => panic!("Expected InvalidParameter"),
        }
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("validator.rs");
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
                "validator.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("validator.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "validator.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_validator_module() {
        let source = include_str!("validator.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "validator.rs must not contain unsafe in production code"
        );
    }
}
