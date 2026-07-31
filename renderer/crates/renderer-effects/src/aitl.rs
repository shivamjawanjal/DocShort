//! AITL effect conversion.
//!
//! Converts AITL effect definitions ([`renderer_core::project::Effect`],
//! a string type name plus a JSON parameter map) into the typed
//! [`Effect`] list consumed by [`EffectsEngine`].
//!
//! Unknown effect types and unparseable parameters are skipped with a
//! warning — the renderer never fails or panics because of an effect.
//! Only effects implemented by this crate are produced.

use renderer_core::project::Effect as AitlEffect;

use crate::effect::{
    BlurParams, BlurType, BorderParams, BrightnessParams, ColorOverlayParams, ContrastParams,
    CropParams, DropShadowParams, Effect, EffectParams, EffectType, GammaParams, GlowParams,
    OpacityParams, SaturationParams, TintParams,
};

/// Converts AITL effects into typed renderer effects, in order.
///
/// Effects with an unknown type name or missing/invalid parameters are
/// skipped with a `tracing::warn`. The result is deterministic: the same
/// input always produces the same output, so callers may convert once
/// and reuse the result across frames.
pub fn from_aitl(effects: &[AitlEffect]) -> Vec<Effect> {
    let mut out = Vec::with_capacity(effects.len());
    for effect in effects {
        match convert_one(effect) {
            Some(converted) => out.push(converted),
            None => tracing::warn!(
                effect_type = %effect.effect_type,
                "Unknown or invalid effect, skipping"
            ),
        }
    }
    out
}

/// Converts a single AITL effect, or returns `None` if the type is
/// unknown or any required parameter is missing or malformed.
fn convert_one(effect: &AitlEffect) -> Option<Effect> {
    let effect_type = EffectType::from_name(&effect.effect_type)?;
    let params = match effect_type {
        EffectType::Brightness => EffectParams::Brightness(BrightnessParams {
            factor: f64_param(effect, "factor")?,
        }),
        EffectType::Contrast => EffectParams::Contrast(ContrastParams {
            factor: f64_param(effect, "factor")?,
        }),
        EffectType::Saturation => EffectParams::Saturation(SaturationParams {
            factor: f64_param(effect, "factor")?,
        }),
        EffectType::Gamma => EffectParams::Gamma(GammaParams {
            gamma: f64_param(effect, "gamma")?,
        }),
        EffectType::Opacity => EffectParams::Opacity(OpacityParams {
            factor: f64_param(effect, "factor")?,
        }),
        EffectType::GaussianBlur => EffectParams::GaussianBlur(BlurParams {
            radius: f64_param(effect, "radius")?,
            blur_type: BlurType::Gaussian,
        }),
        EffectType::BoxBlur => EffectParams::BoxBlur(BlurParams {
            radius: f64_param(effect, "radius")?,
            blur_type: BlurType::Box,
        }),
        EffectType::DropShadow => EffectParams::DropShadow(DropShadowParams {
            offset_x: f64_param(effect, "offset_x")?,
            offset_y: f64_param(effect, "offset_y")?,
            blur_radius: f64_param(effect, "blur_radius")?,
            color: color3_param(effect, "color")?,
            opacity: f64_param(effect, "opacity")?,
        }),
        EffectType::Glow => EffectParams::Glow(GlowParams {
            radius: f64_param(effect, "radius")?,
            threshold: f64_param(effect, "threshold")?,
            intensity: f64_param(effect, "intensity")?,
        }),
        EffectType::ColorOverlay => EffectParams::ColorOverlay(ColorOverlayParams {
            color: color3_param(effect, "color")?,
            opacity: f64_param(effect, "opacity")?,
        }),
        EffectType::Tint => EffectParams::Tint(TintParams {
            color: color3_param(effect, "color")?,
            strength: f64_param(effect, "strength")?,
        }),
        EffectType::Border => EffectParams::Border(BorderParams {
            thickness: u32_param(effect, "thickness")?,
            color: color4_param(effect, "color")?,
        }),
        EffectType::Crop => EffectParams::Crop(CropParams {
            x: u32_param(effect, "x")?,
            y: u32_param(effect, "y")?,
            width: u32_param(effect, "width")?,
            height: u32_param(effect, "height")?,
        }),
        EffectType::Grayscale => EffectParams::Grayscale,
        EffectType::Invert => EffectParams::Invert,
        EffectType::Sepia => EffectParams::Sepia,
    };
    Some(Effect {
        effect_type,
        params,
    })
}

/// Reads a floating-point parameter.
fn f64_param(effect: &AitlEffect, key: &str) -> Option<f64> {
    effect.params.get(key)?.as_f64()
}

/// Reads an unsigned integer parameter.
fn u32_param(effect: &AitlEffect, key: &str) -> Option<u32> {
    let value = effect.params.get(key)?.as_u64()?;
    u32::try_from(value).ok()
}

/// Reads an RGB color parameter `[R, G, B]` in `[0, 255]`.
fn color3_param(effect: &AitlEffect, key: &str) -> Option<[u8; 3]> {
    let values = effect.params.get(key)?.as_array()?;
    if values.len() != 3 {
        return None;
    }
    let mut out = [0u8; 3];
    for (i, value) in values.iter().enumerate() {
        out[i] = u8::try_from(value.as_u64()?).ok()?;
    }
    Some(out)
}

/// Reads an RGBA color parameter `[R, G, B, A]` in `[0, 255]`.
fn color4_param(effect: &AitlEffect, key: &str) -> Option<[u8; 4]> {
    let values = effect.params.get(key)?.as_array()?;
    if values.len() != 4 {
        return None;
    }
    let mut out = [0u8; 4];
    for (i, value) in values.iter().enumerate() {
        out[i] = u8::try_from(value.as_u64()?).ok()?;
    }
    Some(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn aitl(effect_type: &str, params: serde_json::Value) -> AitlEffect {
        serde_json::from_value(serde_json::json!({
            "effect_type": effect_type,
            "params": params,
        }))
        .expect("valid AITL effect json")
    }

    #[test]
    fn converts_all_sixteen_effect_types() {
        let effects = vec![
            aitl("brightness", json!({"factor": 1.5})),
            aitl("contrast", json!({"factor": 1.2})),
            aitl("saturation", json!({"factor": 0.8})),
            aitl("gamma", json!({"gamma": 2.2})),
            aitl("opacity", json!({"factor": 0.5})),
            aitl("gaussian_blur", json!({"radius": 3.0})),
            aitl("box_blur", json!({"radius": 2.0})),
            aitl(
                "drop_shadow",
                json!({
                    "offset_x": 4.0, "offset_y": 4.0, "blur_radius": 8.0,
                    "color": [0, 0, 0], "opacity": 0.5,
                }),
            ),
            aitl(
                "glow",
                json!({"radius": 5.0, "threshold": 0.8, "intensity": 1.5}),
            ),
            aitl(
                "color_overlay",
                json!({"color": [255, 0, 0], "opacity": 0.3}),
            ),
            aitl("tint", json!({"color": [0, 128, 255], "strength": 0.5})),
            aitl("border", json!({"thickness": 10, "color": [0, 0, 0, 255]})),
            aitl(
                "crop",
                json!({"x": 10, "y": 20, "width": 100, "height": 50}),
            ),
            aitl("grayscale", json!({})),
            aitl("invert", json!({})),
            aitl("sepia", json!({})),
        ];
        let converted = from_aitl(&effects);
        assert_eq!(converted.len(), 16);
    }

    #[test]
    fn converts_blur_shorthand_to_gaussian() {
        let converted = from_aitl(&[aitl("blur", json!({"radius": 3.0}))]);
        assert_eq!(converted.len(), 1);
        assert_eq!(converted[0].effect_type, EffectType::GaussianBlur);
    }

    #[test]
    fn tolerates_case_and_separators() {
        let converted = from_aitl(&[aitl(
            "DROP-SHADOW",
            json!({
                "offset_x": 1.0, "offset_y": 1.0, "blur_radius": 2.0,
                "color": [0, 0, 0], "opacity": 0.5,
            }),
        )]);
        assert_eq!(converted.len(), 1);
        assert_eq!(converted[0].effect_type, EffectType::DropShadow);
    }

    #[test]
    fn skips_unknown_effect_type() {
        let converted = from_aitl(&[aitl("neon_glow", json!({}))]);
        assert!(converted.is_empty());
    }

    #[test]
    fn skips_missing_required_param() {
        let converted = from_aitl(&[aitl("brightness", json!({}))]);
        assert!(converted.is_empty());
    }

    #[test]
    fn skips_wrong_param_type() {
        let converted = from_aitl(&[aitl("brightness", json!({"factor": "bright"}))]);
        assert!(converted.is_empty());
    }

    #[test]
    fn skips_malformed_color() {
        let converted = from_aitl(&[aitl(
            "tint",
            json!({
                "color": [0, 128], "strength": 0.5,
            }),
        )]);
        assert!(converted.is_empty());
    }

    #[test]
    fn skips_out_of_range_color() {
        let converted = from_aitl(&[aitl(
            "tint",
            json!({
                "color": [0, 128, 999], "strength": 0.5,
            }),
        )]);
        assert!(converted.is_empty());
    }

    #[test]
    fn preserves_order_and_skips_invalid_between() {
        let effects = vec![
            aitl("brightness", json!({"factor": 1.5})),
            aitl("unknown", json!({})),
            aitl("opacity", json!({"factor": 0.5})),
        ];
        let converted = from_aitl(&effects);
        assert_eq!(converted.len(), 2);
        assert_eq!(converted[0].effect_type, EffectType::Brightness);
        assert_eq!(converted[1].effect_type, EffectType::Opacity);
    }

    #[test]
    fn empty_input_empty_output() {
        assert!(from_aitl(&[]).is_empty());
    }

    #[test]
    fn conversion_is_deterministic() {
        let effects = vec![
            aitl("brightness", json!({"factor": 1.5})),
            aitl("blur", json!({"radius": 2.0})),
        ];
        let json = |list: Vec<Effect>| serde_json::to_string(&list).expect("serialize");
        assert_eq!(json(from_aitl(&effects)), json(from_aitl(&effects)));
    }
}
