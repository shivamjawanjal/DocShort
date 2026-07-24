//! Effect types and parameter definitions.
//!
//! The [`Effect`] struct represents a single visual effect with its
//! type and parameters. The [`EffectType`] enum enumerates all
//! supported effects. Each effect type has a dedicated parameter
//! struct that defines its configuration.
//!
//! # Extensibility
//!
//! New effects can be added by:
//! 1. Adding a variant to [`EffectType`]
//! 2. Adding a parameter struct
//! 3. Adding a `from_name()` match arm
//! 4. Implementing the effect function in the appropriate module
//!
//! No existing APIs change when a new effect is added.

use serde::{Deserialize, Serialize};

/// A single visual effect applied to an RGBA frame.
///
/// # Examples
///
/// ```rust
/// use renderer_effects::effect::{Effect, EffectType, BlurParams, BlurType, EffectParams};
///
/// let effect = Effect {
///     effect_type: EffectType::GaussianBlur,
///     params: EffectParams::GaussianBlur(BlurParams {
///         radius: 5.0,
///         blur_type: BlurType::Gaussian,
///     }),
/// };
/// assert_eq!(effect.effect_type, EffectType::GaussianBlur);
/// ```
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Effect {
    /// The type of effect to apply.
    pub effect_type: EffectType,
    /// Effect-specific parameters.
    #[serde(flatten)]
    pub params: EffectParams,
}

/// Supported visual effect types.
///
/// Each variant maps to a well-known image processing operation.
/// The `Default` implementation returns `Brightness`.
///
/// # Examples
///
/// ```rust
/// use renderer_effects::effect::EffectType;
///
/// let et = EffectType::from_name("blur").unwrap();
/// assert_eq!(et, EffectType::GaussianBlur);
/// ```
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Default, Serialize, Deserialize)]
pub enum EffectType {
    /// Adjust pixel brightness by scaling RGB channels.
    #[default]
    Brightness,

    /// Adjust pixel contrast around a midpoint.
    Contrast,

    /// Adjust color saturation (blend with grayscale).
    Saturation,

    /// Apply gamma correction to RGB channels.
    Gamma,

    /// Multiply pixel alpha by a factor.
    Opacity,

    /// Gaussian blur (separable two-pass).
    GaussianBlur,

    /// Box blur (uniform kernel).
    BoxBlur,

    /// Drop shadow behind opaque pixels.
    DropShadow,

    /// Glow / bloom effect on bright pixels.
    Glow,

    /// Apply a solid color overlay with alpha blending.
    ColorOverlay,

    /// Tint the image toward a target color.
    Tint,

    /// Draw a solid-color border around the frame.
    Border,

    /// Crop the frame to a sub-rectangle.
    Crop,

    /// Convert to grayscale using luminance weights.
    Grayscale,

    /// Invert RGB channels (complement).
    Invert,

    /// Apply a sepia tone filter.
    Sepia,
}

impl std::fmt::Display for EffectType {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Brightness => write!(f, "Brightness"),
            Self::Contrast => write!(f, "Contrast"),
            Self::Saturation => write!(f, "Saturation"),
            Self::Gamma => write!(f, "Gamma"),
            Self::Opacity => write!(f, "Opacity"),
            Self::GaussianBlur => write!(f, "GaussianBlur"),
            Self::BoxBlur => write!(f, "BoxBlur"),
            Self::DropShadow => write!(f, "DropShadow"),
            Self::Glow => write!(f, "Glow"),
            Self::ColorOverlay => write!(f, "ColorOverlay"),
            Self::Tint => write!(f, "Tint"),
            Self::Border => write!(f, "Border"),
            Self::Crop => write!(f, "Crop"),
            Self::Grayscale => write!(f, "Grayscale"),
            Self::Invert => write!(f, "Invert"),
            Self::Sepia => write!(f, "Sepia"),
        }
    }
}

impl EffectType {
    /// Parse an effect type from a name string.
    ///
    /// The comparison is case-insensitive and ignores hyphens
    /// and underscores.
    ///
    /// # Errors
    ///
    /// Returns `None` if the name does not match any known effect.
    pub fn from_name(name: &str) -> Option<Self> {
        let normalized: String = name.chars().filter(|c| !matches!(c, '-' | '_')).collect();
        let lower = normalized.to_lowercase();
        match lower.as_str() {
            "brightness" => Some(Self::Brightness),
            "contrast" => Some(Self::Contrast),
            "saturation" => Some(Self::Saturation),
            "gamma" => Some(Self::Gamma),
            "opacity" => Some(Self::Opacity),
            "gaussianblur" => Some(Self::GaussianBlur),
            "boxblur" => Some(Self::BoxBlur),
            "dropshadow" => Some(Self::DropShadow),
            "glow" => Some(Self::Glow),
            "coloroverlay" => Some(Self::ColorOverlay),
            "tint" => Some(Self::Tint),
            "border" => Some(Self::Border),
            "crop" => Some(Self::Crop),
            "grayscale" => Some(Self::Grayscale),
            "invert" => Some(Self::Invert),
            "sepia" => Some(Self::Sepia),
            // Also accept plain "blur" as GaussianBlur
            "blur" => Some(Self::GaussianBlur),
            _ => None,
        }
    }

    /// Returns the effect type name as a static string.
    pub fn as_str(&self) -> &'static str {
        match self {
            Self::Brightness => "Brightness",
            Self::Contrast => "Contrast",
            Self::Saturation => "Saturation",
            Self::Gamma => "Gamma",
            Self::Opacity => "Opacity",
            Self::GaussianBlur => "GaussianBlur",
            Self::BoxBlur => "BoxBlur",
            Self::DropShadow => "DropShadow",
            Self::Glow => "Glow",
            Self::ColorOverlay => "ColorOverlay",
            Self::Tint => "Tint",
            Self::Border => "Border",
            Self::Crop => "Crop",
            Self::Grayscale => "Grayscale",
            Self::Invert => "Invert",
            Self::Sepia => "Sepia",
        }
    }

    /// Returns all available effect type names.
    pub fn all_names() -> &'static [&'static str] {
        &[
            "Brightness",
            "Contrast",
            "Saturation",
            "Gamma",
            "Opacity",
            "GaussianBlur",
            "BoxBlur",
            "DropShadow",
            "Glow",
            "ColorOverlay",
            "Tint",
            "Border",
            "Crop",
            "Grayscale",
            "Invert",
            "Sepia",
        ]
    }
}

/// Union of all effect parameter types.
///
/// Each variant carries a dedicated parameter struct for one
/// specific effect. The `#[serde(flatten)]` attribute on
/// [`Effect::params`] means the struct fields are serialized
/// directly into the parent JSON object.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "type")]
pub enum EffectParams {
    /// Parameters for [`EffectType::Brightness`].
    #[serde(rename = "brightness")]
    Brightness(BrightnessParams),

    /// Parameters for [`EffectType::Contrast`].
    #[serde(rename = "contrast")]
    Contrast(ContrastParams),

    /// Parameters for [`EffectType::Saturation`].
    #[serde(rename = "saturation")]
    Saturation(SaturationParams),

    /// Parameters for [`EffectType::Gamma`].
    #[serde(rename = "gamma")]
    Gamma(GammaParams),

    /// Parameters for [`EffectType::Opacity`].
    #[serde(rename = "opacity")]
    Opacity(OpacityParams),

    /// Parameters for [`EffectType::GaussianBlur`].
    #[serde(rename = "gaussian_blur")]
    GaussianBlur(BlurParams),

    /// Parameters for [`EffectType::BoxBlur`].
    #[serde(rename = "box_blur")]
    BoxBlur(BlurParams),

    /// Parameters for [`EffectType::DropShadow`].
    #[serde(rename = "drop_shadow")]
    DropShadow(DropShadowParams),

    /// Parameters for [`EffectType::Glow`].
    #[serde(rename = "glow")]
    Glow(GlowParams),

    /// Parameters for [`EffectType::ColorOverlay`].
    #[serde(rename = "color_overlay")]
    ColorOverlay(ColorOverlayParams),

    /// Parameters for [`EffectType::Tint`].
    #[serde(rename = "tint")]
    Tint(TintParams),

    /// Parameters for [`EffectType::Border`].
    #[serde(rename = "border")]
    Border(BorderParams),

    /// Parameters for [`EffectType::Crop`].
    #[serde(rename = "crop")]
    Crop(CropParams),

    /// Parameters for [`EffectType::Grayscale`].
    #[serde(rename = "grayscale")]
    Grayscale,

    /// Parameters for [`EffectType::Invert`].
    #[serde(rename = "invert")]
    Invert,

    /// Parameters for [`EffectType::Sepia`].
    #[serde(rename = "sepia")]
    Sepia,
}

// ------------------------------------------------------------------
// Parameter structs
// ------------------------------------------------------------------

/// Parameters for brightness adjustment.
///
/// `factor` scales each RGB channel: `out = in * factor`.
/// A factor of 1.0 leaves the image unchanged. Values above 1.0
/// brighten, values below 1.0 darken.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct BrightnessParams {
    /// Brightness multiplier (1.0 = no change).
    pub factor: f64,
}

/// Parameters for contrast adjustment.
///
/// `factor` scales the distance from the midpoint (0.5).
/// A factor of 1.0 leaves the image unchanged.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct ContrastParams {
    /// Contrast multiplier (1.0 = no change).
    pub factor: f64,
}

/// Parameters for saturation adjustment.
///
/// `factor` blends between grayscale (0.0) and full color (1.0).
/// Values above 1.0 increase saturation beyond original.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct SaturationParams {
    /// Saturation multiplier (1.0 = no change, 0.0 = grayscale).
    pub factor: f64,
}

/// Parameters for gamma correction.
///
/// `gamma` applies `out = pow(in, 1/gamma)`.
/// A gamma of 1.0 leaves the image unchanged.
/// Values below 1.0 darken, values above 1.0 lighten.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct GammaParams {
    /// Gamma value (1.0 = no change).
    pub gamma: f64,
}

/// Parameters for opacity adjustment.
///
/// `factor` multiplies each pixel's alpha channel.
/// A factor of 1.0 leaves the image unchanged.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct OpacityParams {
    /// Opacity multiplier (1.0 = fully opaque, 0.0 = fully transparent).
    pub factor: f64,
}

/// Blur type selection.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Default, Serialize, Deserialize)]
pub enum BlurType {
    /// Gaussian blur (weighted bell curve kernel).
    #[default]
    Gaussian,
    /// Box blur (uniform average kernel).
    Box,
}

impl std::fmt::Display for BlurType {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Gaussian => write!(f, "Gaussian"),
            Self::Box => write!(f, "Box"),
        }
    }
}

/// Parameters for blur effects.
///
/// `radius` controls the blur strength. Larger values produce
/// stronger blur. The kernel size is `2 * radius + 1`.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct BlurParams {
    /// Blur radius in pixels (must be >= 1.0).
    pub radius: f64,
    /// Type of blur algorithm.
    #[serde(default)]
    pub blur_type: BlurType,
}

/// Parameters for drop shadow effect.
///
/// The shadow is rendered behind the opaque pixels of the image
/// with the given offset, blur, color, and opacity.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct DropShadowParams {
    /// Horizontal offset in pixels (positive = right).
    pub offset_x: f64,
    /// Vertical offset in pixels (positive = down).
    pub offset_y: f64,
    /// Blur radius for the shadow (must be >= 1.0).
    pub blur_radius: f64,
    /// Shadow color as `[R, G, B]` in `[0, 255]`.
    pub color: [u8; 3],
    /// Shadow opacity in `[0.0, 1.0]`.
    pub opacity: f64,
}

/// Parameters for glow / bloom effect.
///
/// Pixels brighter than `threshold` are extracted, blurred, and
/// composited back onto the original image with the given
/// `intensity`.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct GlowParams {
    /// Blur radius for the glow (must be >= 1.0).
    pub radius: f64,
    /// Luminance threshold in `[0.0, 1.0]` — pixels above this
    /// contribute to the glow.
    pub threshold: f64,
    /// Glow intensity multiplier (1.0 = standard).
    pub intensity: f64,
}

/// Parameters for color overlay effect.
///
/// A solid color is blended over the image with the given alpha.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct ColorOverlayParams {
    /// Overlay color as `[R, G, B]` in `[0, 255]`.
    pub color: [u8; 3],
    /// Overlay opacity in `[0.0, 1.0]`.
    pub opacity: f64,
}

/// Parameters for tint effect.
///
/// The image is blended toward the tint color. A `strength` of
/// 0.0 leaves the image unchanged; 1.0 fully replaces all color.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct TintParams {
    /// Target tint color as `[R, G, B]` in `[0, 255]`.
    pub color: [u8; 3],
    /// Tint strength in `[0.0, 1.0]` (0.0 = no tint).
    pub strength: f64,
}

/// Parameters for border effect.
///
/// A solid-color border is drawn around the frame. The border
/// reduces the visible content area by the specified thickness
/// on each side.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct BorderParams {
    /// Border thickness in pixels on each side.
    pub thickness: u32,
    /// Border color as `[R, G, B, A]` in `[0, 255]`.
    pub color: [u8; 4],
}

/// Parameters for crop effect.
///
/// The frame is cropped to the specified rectangle. Coordinates
/// are clamped to the frame dimensions.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct CropParams {
    /// Left edge (inclusive).
    pub x: u32,
    /// Top edge (inclusive).
    pub y: u32,
    /// Crop width in pixels.
    pub width: u32,
    /// Crop height in pixels.
    pub height: u32,
}

#[cfg(test)]
mod tests {
    use super::*;

    // ------------------------------------------------------------------
    // EffectType tests
    // ------------------------------------------------------------------

    #[test]
    fn effect_type_default_is_brightness() {
        assert_eq!(EffectType::default(), EffectType::Brightness);
    }

    #[test]
    fn effect_type_display() {
        assert_eq!(EffectType::Brightness.to_string(), "Brightness");
        assert_eq!(EffectType::GaussianBlur.to_string(), "GaussianBlur");
        assert_eq!(EffectType::BoxBlur.to_string(), "BoxBlur");
        assert_eq!(EffectType::DropShadow.to_string(), "DropShadow");
        assert_eq!(EffectType::Glow.to_string(), "Glow");
        assert_eq!(EffectType::ColorOverlay.to_string(), "ColorOverlay");
        assert_eq!(EffectType::Tint.to_string(), "Tint");
        assert_eq!(EffectType::Border.to_string(), "Border");
        assert_eq!(EffectType::Crop.to_string(), "Crop");
        assert_eq!(EffectType::Grayscale.to_string(), "Grayscale");
        assert_eq!(EffectType::Invert.to_string(), "Invert");
        assert_eq!(EffectType::Sepia.to_string(), "Sepia");
        assert_eq!(EffectType::Opacity.to_string(), "Opacity");
        assert_eq!(EffectType::Contrast.to_string(), "Contrast");
        assert_eq!(EffectType::Saturation.to_string(), "Saturation");
        assert_eq!(EffectType::Gamma.to_string(), "Gamma");
    }

    #[test]
    fn effect_type_as_str() {
        assert_eq!(EffectType::Brightness.as_str(), "Brightness");
        assert_eq!(EffectType::Sepia.as_str(), "Sepia");
    }

    #[test]
    fn effect_type_from_name_normal() {
        assert_eq!(
            EffectType::from_name("Brightness"),
            Some(EffectType::Brightness)
        );
        assert_eq!(
            EffectType::from_name("brightness"),
            Some(EffectType::Brightness)
        );
        assert_eq!(
            EffectType::from_name("BRIGHTNESS"),
            Some(EffectType::Brightness)
        );
    }

    #[test]
    fn effect_type_from_name_all_variants() {
        let cases: &[(&str, EffectType)] = &[
            ("Brightness", EffectType::Brightness),
            ("Contrast", EffectType::Contrast),
            ("Saturation", EffectType::Saturation),
            ("Gamma", EffectType::Gamma),
            ("Opacity", EffectType::Opacity),
            ("GaussianBlur", EffectType::GaussianBlur),
            ("BoxBlur", EffectType::BoxBlur),
            ("DropShadow", EffectType::DropShadow),
            ("Glow", EffectType::Glow),
            ("ColorOverlay", EffectType::ColorOverlay),
            ("Tint", EffectType::Tint),
            ("Border", EffectType::Border),
            ("Crop", EffectType::Crop),
            ("Grayscale", EffectType::Grayscale),
            ("Invert", EffectType::Invert),
            ("Sepia", EffectType::Sepia),
        ];
        for &(name, expected) in cases {
            assert_eq!(
                EffectType::from_name(name),
                Some(expected),
                "from_name({name}) failed"
            );
        }
    }

    #[test]
    fn effect_type_from_name_blur_shorthand() {
        assert_eq!(
            EffectType::from_name("blur"),
            Some(EffectType::GaussianBlur)
        );
    }

    #[test]
    fn effect_type_from_name_unknown() {
        assert_eq!(EffectType::from_name("NeonGlow"), None);
        assert_eq!(EffectType::from_name(""), None);
    }

    #[test]
    fn effect_type_from_name_underscore_hyphen_tolerance() {
        assert_eq!(
            EffectType::from_name("drop_shadow"),
            Some(EffectType::DropShadow)
        );
        assert_eq!(
            EffectType::from_name("color-overlay"),
            Some(EffectType::ColorOverlay)
        );
        assert_eq!(EffectType::from_name("box-blur"), Some(EffectType::BoxBlur));
    }

    #[test]
    fn effect_type_all_names_count() {
        assert_eq!(EffectType::all_names().len(), 16);
    }

    #[test]
    fn effect_type_serde_roundtrip() {
        let types = [
            EffectType::Brightness,
            EffectType::Contrast,
            EffectType::Saturation,
            EffectType::Gamma,
            EffectType::Opacity,
            EffectType::GaussianBlur,
            EffectType::BoxBlur,
            EffectType::DropShadow,
            EffectType::Glow,
            EffectType::ColorOverlay,
            EffectType::Tint,
            EffectType::Border,
            EffectType::Crop,
            EffectType::Grayscale,
            EffectType::Invert,
            EffectType::Sepia,
        ];
        for et in types {
            let json = serde_json::to_string(&et).unwrap();
            let parsed: EffectType = serde_json::from_str(&json).unwrap();
            assert_eq!(et, parsed);
        }
    }

    #[test]
    fn effect_type_debug() {
        let dbg = format!("{:?}", EffectType::Sepia);
        assert!(dbg.contains("Sepia"));
    }

    #[test]
    fn effect_type_clone_copy() {
        let et = EffectType::Glow;
        let c = et;
        assert_eq!(et, c);
    }

    #[test]
    fn effect_type_eq() {
        assert_eq!(EffectType::Brightness, EffectType::Brightness);
        assert_ne!(EffectType::Brightness, EffectType::Sepia);
    }

    // ------------------------------------------------------------------
    // BlurType tests
    // ------------------------------------------------------------------

    #[test]
    fn blur_type_default() {
        assert_eq!(BlurType::default(), BlurType::Gaussian);
    }

    #[test]
    fn blur_type_display() {
        assert_eq!(BlurType::Gaussian.to_string(), "Gaussian");
        assert_eq!(BlurType::Box.to_string(), "Box");
    }

    // ------------------------------------------------------------------
    // Effect struct tests
    // ------------------------------------------------------------------

    #[test]
    fn effect_construction_brightness() {
        let effect = Effect {
            effect_type: EffectType::Brightness,
            params: EffectParams::Brightness(BrightnessParams { factor: 1.5 }),
        };
        assert_eq!(effect.effect_type, EffectType::Brightness);
    }

    #[test]
    fn effect_construction_blur() {
        let effect = Effect {
            effect_type: EffectType::GaussianBlur,
            params: EffectParams::GaussianBlur(BlurParams {
                radius: 5.0,
                blur_type: BlurType::Gaussian,
            }),
        };
        assert_eq!(effect.effect_type, EffectType::GaussianBlur);
    }

    #[test]
    fn effect_construction_shadow() {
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
        assert_eq!(effect.effect_type, EffectType::DropShadow);
    }

    // ------------------------------------------------------------------
    // Parameter struct tests
    // ------------------------------------------------------------------

    #[test]
    fn brightness_params_serde() {
        let params = BrightnessParams { factor: 1.5 };
        let json = serde_json::to_string(&params).unwrap();
        assert!(json.contains("1.5"));
        let parsed: BrightnessParams = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed, params);
    }

    #[test]
    fn contrast_params_serde() {
        let params = ContrastParams { factor: 2.0 };
        let json = serde_json::to_string(&params).unwrap();
        let parsed: ContrastParams = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed, params);
    }

    #[test]
    fn saturation_params_serde() {
        let params = SaturationParams { factor: 0.5 };
        let json = serde_json::to_string(&params).unwrap();
        let parsed: SaturationParams = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed, params);
    }

    #[test]
    fn gamma_params_serde() {
        let params = GammaParams { gamma: 2.2 };
        let json = serde_json::to_string(&params).unwrap();
        let parsed: GammaParams = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed, params);
    }

    #[test]
    fn opacity_params_serde() {
        let params = OpacityParams { factor: 0.75 };
        let json = serde_json::to_string(&params).unwrap();
        let parsed: OpacityParams = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed, params);
    }

    #[test]
    fn blur_params_serde() {
        let params = BlurParams {
            radius: 3.0,
            blur_type: BlurType::Box,
        };
        let json = serde_json::to_string(&params).unwrap();
        let parsed: BlurParams = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed, params);
    }

    #[test]
    fn drop_shadow_params_serde() {
        let params = DropShadowParams {
            offset_x: 4.0,
            offset_y: 4.0,
            blur_radius: 8.0,
            color: [0, 0, 0],
            opacity: 0.5,
        };
        let json = serde_json::to_string(&params).unwrap();
        let parsed: DropShadowParams = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed, params);
    }

    #[test]
    fn glow_params_serde() {
        let params = GlowParams {
            radius: 10.0,
            threshold: 0.8,
            intensity: 1.5,
        };
        let json = serde_json::to_string(&params).unwrap();
        let parsed: GlowParams = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed, params);
    }

    #[test]
    fn color_overlay_params_serde() {
        let params = ColorOverlayParams {
            color: [255, 0, 0],
            opacity: 0.3,
        };
        let json = serde_json::to_string(&params).unwrap();
        let parsed: ColorOverlayParams = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed, params);
    }

    #[test]
    fn tint_params_serde() {
        let params = TintParams {
            color: [0, 128, 255],
            strength: 0.5,
        };
        let json = serde_json::to_string(&params).unwrap();
        let parsed: TintParams = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed, params);
    }

    #[test]
    fn border_params_serde() {
        let params = BorderParams {
            thickness: 10,
            color: [0, 0, 0, 255],
        };
        let json = serde_json::to_string(&params).unwrap();
        let parsed: BorderParams = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed, params);
    }

    #[test]
    fn crop_params_serde() {
        let params = CropParams {
            x: 10,
            y: 20,
            width: 100,
            height: 50,
        };
        let json = serde_json::to_string(&params).unwrap();
        let parsed: CropParams = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed, params);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("effect.rs");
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
                "effect.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("effect.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "effect.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_effect_module() {
        let source = include_str!("effect.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "effect.rs must not contain unsafe in production code"
        );
    }
}
