//! Image format detection and support.
//!
//! Supported image formats for the rendering pipeline:
//! PNG, JPEG, WebP, BMP, TIFF.
//!
//! Format detection works via:
//! 1. Magic bytes (file header) — most reliable
//! 2. File extension — fallback when magic bytes unavailable
//!
//! All format variants map to [`image::ImageFormat`] for the
//! underlying decode/encode operations.

use serde::{Deserialize, Serialize};

/// Supported image formats.
///
/// Only these formats are accepted by the rendering pipeline.
/// Attempting to decode an unsupported format returns
/// [`crate::error::ImageError::UnsupportedFormat`].
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum ImageFormat {
    /// PNG — lossless, alpha support. Magic: `[0x89, 0x50, 0x4E, 0x47]`.
    Png,
    /// JPEG — lossy, no alpha. Magic: `[0xFF, 0xD8, 0xFF]`.
    Jpeg,
    /// WebP — lossy/lossless, alpha support. Magic: `RIFF....WEBP`.
    Webp,
    /// BMP — uncompressed, no alpha. Magic: `[0x42, 0x4D]`.
    Bmp,
    /// TIFF — lossless, alpha support. Magic: `II` or `MM`.
    Tiff,
}

impl ImageFormat {
    /// Returns the file extension (including dot) for this format.
    pub fn extension(&self) -> &'static str {
        match self {
            Self::Png => ".png",
            Self::Jpeg => ".jpg",
            Self::Webp => ".webp",
            Self::Bmp => ".bmp",
            Self::Tiff => ".tiff",
        }
    }

    /// Returns the MIME type for this format.
    pub fn mime_type(&self) -> &'static str {
        match self {
            Self::Png => "image/png",
            Self::Jpeg => "image/jpeg",
            Self::Webp => "image/webp",
            Self::Bmp => "image/bmp",
            Self::Tiff => "image/tiff",
        }
    }

    /// Returns the format name as a human-readable string.
    pub fn name(&self) -> &'static str {
        match self {
            Self::Png => "PNG",
            Self::Jpeg => "JPEG",
            Self::Webp => "WebP",
            Self::Bmp => "BMP",
            Self::Tiff => "TIFF",
        }
    }

    /// Maps to the corresponding [`image::ImageFormat`] for the
    /// underlying `image` crate decode/encode operations.
    pub fn to_image_format(&self) -> image::ImageFormat {
        match self {
            Self::Png => image::ImageFormat::Png,
            Self::Jpeg => image::ImageFormat::Jpeg,
            Self::Webp => image::ImageFormat::WebP,
            Self::Bmp => image::ImageFormat::Bmp,
            Self::Tiff => image::ImageFormat::Tiff,
        }
    }

    /// Returns whether this format supports an alpha channel.
    pub fn supports_alpha(&self) -> bool {
        match self {
            Self::Png | Self::Webp | Self::Tiff => true,
            Self::Jpeg | Self::Bmp => false,
        }
    }

    /// Detect the format from the first bytes of a file (magic bytes).
    ///
    /// Returns `None` if the magic bytes do not match any supported format.
    pub fn from_magic_bytes(data: &[u8]) -> Option<Self> {
        if data.len() < 4 {
            return None;
        }

        // PNG: 89 50 4E 47 0D 0A 1A 0A
        if data.len() >= 8 && &data[0..8] == b"\x89PNG\r\n\x1a\n" {
            return Some(Self::Png);
        }

        // JPEG: FF D8 FF
        if data.len() >= 3 && data[0] == 0xFF && data[1] == 0xD8 && data[2] == 0xFF {
            return Some(Self::Jpeg);
        }

        // WebP: RIFF....WEBP
        if data.len() >= 12 && &data[0..4] == b"RIFF" && &data[8..12] == b"WEBP" {
            return Some(Self::Webp);
        }

        // BMP: 42 4D
        if data[0] == 0x42 && data[1] == 0x4D {
            return Some(Self::Bmp);
        }

        // TIFF: II (little-endian) or MM (big-endian)
        if (data[0] == 0x49 && data[1] == 0x49) || (data[0] == 0x4D && data[1] == 0x4D) {
            return Some(Self::Tiff);
        }

        None
    }

    /// Detect the format from a file extension (case-insensitive).
    ///
    /// Accepts both with and without leading dot.  Returns `None` if
    /// the extension does not match a supported format.
    pub fn from_extension(ext: &str) -> Option<Self> {
        let lower = ext.to_lowercase();
        let bare = lower.strip_prefix('.').unwrap_or(&lower);
        match bare {
            "png" => Some(Self::Png),
            "jpg" | "jpeg" => Some(Self::Jpeg),
            "webp" => Some(Self::Webp),
            "bmp" => Some(Self::Bmp),
            "tiff" | "tif" => Some(Self::Tiff),
            _ => None,
        }
    }

    /// Returns an iterator over all supported formats.
    pub fn all() -> &'static [ImageFormat] {
        &[Self::Png, Self::Jpeg, Self::Webp, Self::Bmp, Self::Tiff]
    }

    /// Returns the maximum header size needed for magic-byte detection.
    pub fn max_header_size() -> usize {
        12 // RIFF....WEBP is 12 bytes
    }
}

impl std::fmt::Display for ImageFormat {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{}", self.name())
    }
}

/// Color space of a decoded image.
///
/// All images are ultimately converted to RGBA for the rendering
/// pipeline, but this tracks the original color space before conversion.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum ColorSpace {
    /// 8-bit grayscale, no alpha.
    Luma,
    /// 8-bit grayscale with alpha.
    LumaAlpha,
    /// 8-bit RGB, no alpha.
    Rgb,
    /// 8-bit RGBA.
    Rgba,
    /// 8-bit BGR, no alpha.
    Bgr,
    /// 8-bit BGRA.
    Bgra,
}

impl ColorSpace {
    /// Returns whether this color space includes an alpha channel.
    pub fn has_alpha(&self) -> bool {
        matches!(self, Self::LumaAlpha | Self::Rgba | Self::Bgra)
    }

    /// Returns the number of channels in this color space.
    pub fn channel_count(&self) -> u8 {
        match self {
            Self::Luma => 1,
            Self::LumaAlpha => 2,
            Self::Rgb => 3,
            Self::Rgba => 4,
            Self::Bgr => 3,
            Self::Bgra => 4,
        }
    }

    /// Returns the color space name as a human-readable string.
    pub fn name(&self) -> &'static str {
        match self {
            Self::Luma => "Luma",
            Self::LumaAlpha => "LumaAlpha",
            Self::Rgb => "RGB",
            Self::Rgba => "RGBA",
            Self::Bgr => "BGR",
            Self::Bgra => "BGRA",
        }
    }

    /// Maps a [`image::ColorType`] to the corresponding [`ColorSpace`].
    pub fn from_color_type(ct: image::ColorType) -> Self {
        match ct {
            image::ColorType::L8 => Self::Luma,
            image::ColorType::La8 => Self::LumaAlpha,
            image::ColorType::Rgb8 => Self::Rgb,
            image::ColorType::Rgba8 => Self::Rgba,
            // 16-bit and 32F types approximate to the closest 8-bit space
            image::ColorType::L16 => Self::Luma,
            image::ColorType::La16 => Self::LumaAlpha,
            image::ColorType::Rgb16 => Self::Rgb,
            image::ColorType::Rgba16 => Self::Rgba,
            image::ColorType::Rgb32F => Self::Rgb,
            image::ColorType::Rgba32F => Self::Rgba,
            // Non-exhaustive: future variants default to Rgb
            _ => Self::Rgb,
        }
    }
}

impl std::fmt::Display for ColorSpace {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{}", self.name())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // ------------------------------------------------------------------
    // ImageFormat extension tests
    // ------------------------------------------------------------------

    #[test]
    fn format_extension_png() {
        assert_eq!(ImageFormat::Png.extension(), ".png");
    }

    #[test]
    fn format_extension_jpeg() {
        assert_eq!(ImageFormat::Jpeg.extension(), ".jpg");
    }

    #[test]
    fn format_extension_webp() {
        assert_eq!(ImageFormat::Webp.extension(), ".webp");
    }

    #[test]
    fn format_extension_bmp() {
        assert_eq!(ImageFormat::Bmp.extension(), ".bmp");
    }

    #[test]
    fn format_extension_tiff() {
        assert_eq!(ImageFormat::Tiff.extension(), ".tiff");
    }

    // ------------------------------------------------------------------
    // ImageFormat mime type tests
    // ------------------------------------------------------------------

    #[test]
    fn format_mime_png() {
        assert_eq!(ImageFormat::Png.mime_type(), "image/png");
    }

    #[test]
    fn format_mime_jpeg() {
        assert_eq!(ImageFormat::Jpeg.mime_type(), "image/jpeg");
    }

    #[test]
    fn format_mime_webp() {
        assert_eq!(ImageFormat::Webp.mime_type(), "image/webp");
    }

    #[test]
    fn format_mime_bmp() {
        assert_eq!(ImageFormat::Bmp.mime_type(), "image/bmp");
    }

    #[test]
    fn format_mime_tiff() {
        assert_eq!(ImageFormat::Tiff.mime_type(), "image/tiff");
    }

    // ------------------------------------------------------------------
    // ImageFormat name tests
    // ------------------------------------------------------------------

    #[test]
    fn format_name_png() {
        assert_eq!(ImageFormat::Png.name(), "PNG");
    }

    #[test]
    fn format_name_jpeg() {
        assert_eq!(ImageFormat::Jpeg.name(), "JPEG");
    }

    #[test]
    fn format_name_webp() {
        assert_eq!(ImageFormat::Webp.name(), "WebP");
    }

    #[test]
    fn format_name_bmp() {
        assert_eq!(ImageFormat::Bmp.name(), "BMP");
    }

    #[test]
    fn format_name_tiff() {
        assert_eq!(ImageFormat::Tiff.name(), "TIFF");
    }

    // ------------------------------------------------------------------
    // ImageFormat to_image_format tests
    // ------------------------------------------------------------------

    #[test]
    fn format_to_image_format_png() {
        assert_eq!(ImageFormat::Png.to_image_format(), image::ImageFormat::Png);
    }

    #[test]
    fn format_to_image_format_jpeg() {
        assert_eq!(
            ImageFormat::Jpeg.to_image_format(),
            image::ImageFormat::Jpeg
        );
    }

    #[test]
    fn format_to_image_format_webp() {
        assert_eq!(
            ImageFormat::Webp.to_image_format(),
            image::ImageFormat::WebP
        );
    }

    #[test]
    fn format_to_image_format_bmp() {
        assert_eq!(ImageFormat::Bmp.to_image_format(), image::ImageFormat::Bmp);
    }

    #[test]
    fn format_to_image_format_tiff() {
        assert_eq!(
            ImageFormat::Tiff.to_image_format(),
            image::ImageFormat::Tiff
        );
    }

    // ------------------------------------------------------------------
    // ImageFormat alpha support tests
    // ------------------------------------------------------------------

    #[test]
    fn format_supports_alpha_png() {
        assert!(ImageFormat::Png.supports_alpha());
    }

    #[test]
    fn format_supports_alpha_jpeg() {
        assert!(!ImageFormat::Jpeg.supports_alpha());
    }

    #[test]
    fn format_supports_alpha_webp() {
        assert!(ImageFormat::Webp.supports_alpha());
    }

    #[test]
    fn format_supports_alpha_bmp() {
        assert!(!ImageFormat::Bmp.supports_alpha());
    }

    #[test]
    fn format_supports_alpha_tiff() {
        assert!(ImageFormat::Tiff.supports_alpha());
    }

    // ------------------------------------------------------------------
    // Magic bytes detection tests
    // ------------------------------------------------------------------

    #[test]
    fn magic_bytes_png() {
        let header: [u8; 12] = [
            0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, 0x00, 0x00, 0x00, 0x00,
        ];
        assert_eq!(
            ImageFormat::from_magic_bytes(&header),
            Some(ImageFormat::Png)
        );
    }

    #[test]
    fn magic_bytes_jpeg() {
        let header: [u8; 12] = [
            0xFF, 0xD8, 0xFF, 0xE0, 0x00, 0x10, 0x4A, 0x46, 0x49, 0x46, 0x00, 0x01,
        ];
        assert_eq!(
            ImageFormat::from_magic_bytes(&header),
            Some(ImageFormat::Jpeg)
        );
    }

    #[test]
    fn magic_bytes_webp() {
        let header: [u8; 12] = [
            b'R', b'I', b'F', b'F', 0x00, 0x00, 0x00, 0x00, b'W', b'E', b'B', b'P',
        ];
        assert_eq!(
            ImageFormat::from_magic_bytes(&header),
            Some(ImageFormat::Webp)
        );
    }

    #[test]
    fn magic_bytes_bmp() {
        let header: [u8; 12] = [
            0x42, 0x4D, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        ];
        assert_eq!(
            ImageFormat::from_magic_bytes(&header),
            Some(ImageFormat::Bmp)
        );
    }

    #[test]
    fn magic_bytes_tiff_little_endian() {
        let header: [u8; 12] = [
            0x49, 0x49, 0x2A, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        ];
        assert_eq!(
            ImageFormat::from_magic_bytes(&header),
            Some(ImageFormat::Tiff)
        );
    }

    #[test]
    fn magic_bytes_tiff_big_endian() {
        let header: [u8; 12] = [
            0x4D, 0x4D, 0x00, 0x2A, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        ];
        assert_eq!(
            ImageFormat::from_magic_bytes(&header),
            Some(ImageFormat::Tiff)
        );
    }

    #[test]
    fn magic_bytes_unknown() {
        let header: [u8; 12] = [
            0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        ];
        assert_eq!(ImageFormat::from_magic_bytes(&header), None);
    }

    #[test]
    fn magic_bytes_too_short() {
        let header: [u8; 2] = [0xFF, 0xD8];
        assert_eq!(ImageFormat::from_magic_bytes(&header), None);
    }

    #[test]
    fn magic_bytes_empty() {
        assert_eq!(ImageFormat::from_magic_bytes(&[]), None);
    }

    // ------------------------------------------------------------------
    // Extension detection tests
    // ------------------------------------------------------------------

    #[test]
    fn extension_png() {
        assert_eq!(ImageFormat::from_extension(".png"), Some(ImageFormat::Png));
        assert_eq!(ImageFormat::from_extension("png"), Some(ImageFormat::Png));
        assert_eq!(ImageFormat::from_extension(".PNG"), Some(ImageFormat::Png));
    }

    #[test]
    fn extension_jpg() {
        assert_eq!(ImageFormat::from_extension(".jpg"), Some(ImageFormat::Jpeg));
        assert_eq!(
            ImageFormat::from_extension(".jpeg"),
            Some(ImageFormat::Jpeg)
        );
        assert_eq!(ImageFormat::from_extension("jpg"), Some(ImageFormat::Jpeg));
        assert_eq!(ImageFormat::from_extension("jpeg"), Some(ImageFormat::Jpeg));
        assert_eq!(ImageFormat::from_extension(".JPG"), Some(ImageFormat::Jpeg));
    }

    #[test]
    fn extension_webp() {
        assert_eq!(
            ImageFormat::from_extension(".webp"),
            Some(ImageFormat::Webp)
        );
        assert_eq!(ImageFormat::from_extension("webp"), Some(ImageFormat::Webp));
    }

    #[test]
    fn extension_bmp() {
        assert_eq!(ImageFormat::from_extension(".bmp"), Some(ImageFormat::Bmp));
        assert_eq!(ImageFormat::from_extension("bmp"), Some(ImageFormat::Bmp));
    }

    #[test]
    fn extension_tiff() {
        assert_eq!(
            ImageFormat::from_extension(".tiff"),
            Some(ImageFormat::Tiff)
        );
        assert_eq!(ImageFormat::from_extension(".tif"), Some(ImageFormat::Tiff));
        assert_eq!(ImageFormat::from_extension("tiff"), Some(ImageFormat::Tiff));
        assert_eq!(ImageFormat::from_extension("tif"), Some(ImageFormat::Tiff));
    }

    #[test]
    fn extension_unknown() {
        assert_eq!(ImageFormat::from_extension(".gif"), None);
        assert_eq!(ImageFormat::from_extension(".svg"), None);
        assert_eq!(ImageFormat::from_extension(".ico"), None);
        assert_eq!(ImageFormat::from_extension(""), None);
    }

    // ------------------------------------------------------------------
    // All formats tests
    // ------------------------------------------------------------------

    #[test]
    fn all_formats_count() {
        assert_eq!(ImageFormat::all().len(), 5);
    }

    #[test]
    fn all_formats_contains_png() {
        assert!(ImageFormat::all().contains(&ImageFormat::Png));
    }

    #[test]
    fn all_formats_contains_jpeg() {
        assert!(ImageFormat::all().contains(&ImageFormat::Jpeg));
    }

    #[test]
    fn all_formats_contains_webp() {
        assert!(ImageFormat::all().contains(&ImageFormat::Webp));
    }

    #[test]
    fn all_formats_contains_bmp() {
        assert!(ImageFormat::all().contains(&ImageFormat::Bmp));
    }

    #[test]
    fn all_formats_contains_tiff() {
        assert!(ImageFormat::all().contains(&ImageFormat::Tiff));
    }

    #[test]
    fn max_header_size() {
        assert_eq!(ImageFormat::max_header_size(), 12);
    }

    // ------------------------------------------------------------------
    // Display tests
    // ------------------------------------------------------------------

    #[test]
    fn format_display() {
        assert_eq!(ImageFormat::Png.to_string(), "PNG");
        assert_eq!(ImageFormat::Jpeg.to_string(), "JPEG");
        assert_eq!(ImageFormat::Webp.to_string(), "WebP");
        assert_eq!(ImageFormat::Bmp.to_string(), "BMP");
        assert_eq!(ImageFormat::Tiff.to_string(), "TIFF");
    }

    // ------------------------------------------------------------------
    // ColorSpace tests
    // ------------------------------------------------------------------

    #[test]
    fn color_space_has_alpha() {
        assert!(!ColorSpace::Luma.has_alpha());
        assert!(ColorSpace::LumaAlpha.has_alpha());
        assert!(!ColorSpace::Rgb.has_alpha());
        assert!(ColorSpace::Rgba.has_alpha());
        assert!(!ColorSpace::Bgr.has_alpha());
        assert!(ColorSpace::Bgra.has_alpha());
    }

    #[test]
    fn color_space_channel_count() {
        assert_eq!(ColorSpace::Luma.channel_count(), 1);
        assert_eq!(ColorSpace::LumaAlpha.channel_count(), 2);
        assert_eq!(ColorSpace::Rgb.channel_count(), 3);
        assert_eq!(ColorSpace::Rgba.channel_count(), 4);
        assert_eq!(ColorSpace::Bgr.channel_count(), 3);
        assert_eq!(ColorSpace::Bgra.channel_count(), 4);
    }

    #[test]
    fn color_space_name() {
        assert_eq!(ColorSpace::Luma.name(), "Luma");
        assert_eq!(ColorSpace::LumaAlpha.name(), "LumaAlpha");
        assert_eq!(ColorSpace::Rgb.name(), "RGB");
        assert_eq!(ColorSpace::Rgba.name(), "RGBA");
        assert_eq!(ColorSpace::Bgr.name(), "BGR");
        assert_eq!(ColorSpace::Bgra.name(), "BGRA");
    }

    #[test]
    fn color_space_display() {
        assert_eq!(ColorSpace::Rgba.to_string(), "RGBA");
        assert_eq!(ColorSpace::Bgr.to_string(), "BGR");
    }

    #[test]
    fn color_space_from_color_type_luma() {
        assert_eq!(
            ColorSpace::from_color_type(image::ColorType::L8),
            ColorSpace::Luma
        );
    }

    #[test]
    fn color_space_from_color_type_luma_alpha() {
        assert_eq!(
            ColorSpace::from_color_type(image::ColorType::La8),
            ColorSpace::LumaAlpha
        );
    }

    #[test]
    fn color_space_from_color_type_rgb() {
        assert_eq!(
            ColorSpace::from_color_type(image::ColorType::Rgb8),
            ColorSpace::Rgb
        );
    }

    #[test]
    fn color_space_from_color_type_rgba() {
        assert_eq!(
            ColorSpace::from_color_type(image::ColorType::Rgba8),
            ColorSpace::Rgba
        );
    }

    #[test]
    fn color_space_from_color_type_16bit_rgb() {
        assert_eq!(
            ColorSpace::from_color_type(image::ColorType::Rgb16),
            ColorSpace::Rgb
        );
    }

    #[test]
    fn color_space_from_color_type_float_rgba() {
        assert_eq!(
            ColorSpace::from_color_type(image::ColorType::Rgba32F),
            ColorSpace::Rgba
        );
    }

    // ------------------------------------------------------------------
    // Serialization tests
    // ------------------------------------------------------------------

    #[test]
    fn format_serde_roundtrip() {
        let formats = vec![
            ImageFormat::Png,
            ImageFormat::Jpeg,
            ImageFormat::Webp,
            ImageFormat::Bmp,
            ImageFormat::Tiff,
        ];
        for fmt in formats {
            let json = serde_json::to_string(&fmt).unwrap();
            let parsed: ImageFormat = serde_json::from_str(&json).unwrap();
            assert_eq!(fmt, parsed);
        }
    }

    #[test]
    fn color_space_serde_roundtrip() {
        let spaces = vec![
            ColorSpace::Luma,
            ColorSpace::LumaAlpha,
            ColorSpace::Rgb,
            ColorSpace::Rgba,
            ColorSpace::Bgr,
            ColorSpace::Bgra,
        ];
        for cs in spaces {
            let json = serde_json::to_string(&cs).unwrap();
            let parsed: ColorSpace = serde_json::from_str(&json).unwrap();
            assert_eq!(cs, parsed);
        }
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_formats_module() {
        let source = include_str!("formats.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "formats.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("formats.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.starts_with("#[") || trimmed.is_empty() {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "formats.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("formats.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "formats.rs must not contain println!"
        );
    }
}
