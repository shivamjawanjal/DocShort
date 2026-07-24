//! Image metadata extraction and representation.
//!
//! [`ImageMetadata`] captures the essential properties of a decoded
//! image -- dimensions, format, color space, alpha support -- without
//! holding the pixel data itself.  Metadata is extracted during the
//! decode phase and stored alongside the [`image::RgbaImage`] in the
//! cache.

use std::path::Path;

use serde::{Deserialize, Serialize};

use crate::error::ImageError;
use crate::formats::{ColorSpace, ImageFormat};

/// Metadata for a decoded image.
///
/// This struct is produced by the decoder and stored in the image cache
/// alongside the pixel data.  It provides fast access to image
/// properties without re-reading the file.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct ImageMetadata {
    /// Width in pixels.
    pub width: u32,
    /// Height in pixels.
    pub height: u32,
    /// Detected image format.
    pub format: ImageFormat,
    /// Original color space before conversion to RGBA.
    pub color_space: ColorSpace,
    /// Whether the original image had an alpha channel.
    pub has_alpha: bool,
    /// File size in bytes.
    pub file_size: u64,
}

impl ImageMetadata {
    /// Creates metadata from raw components.
    pub fn new(
        width: u32,
        height: u32,
        format: ImageFormat,
        color_space: ColorSpace,
        has_alpha: bool,
        file_size: u64,
    ) -> Self {
        Self {
            width,
            height,
            format,
            color_space,
            has_alpha,
            file_size,
        }
    }

    /// Extracts metadata from a decoded DynamicImage.
    pub fn from_dynamic_image(
        img: &image::DynamicImage,
        format: ImageFormat,
        file_size: u64,
    ) -> Self {
        let color_space = ColorSpace::from_color_type(img.color());
        Self {
            width: img.width(),
            height: img.height(),
            format,
            color_space,
            has_alpha: color_space.has_alpha(),
            file_size,
        }
    }

    /// Extracts metadata from a file on disk.
    ///
    /// Decodes the full image to obtain dimensions.  Use this when
    /// you need metadata without holding the pixel buffer.
    pub fn from_file(path: &Path, format: ImageFormat) -> Result<Self, ImageError> {
        let file_meta = std::fs::metadata(path).map_err(|e| ImageError::Io {
            message: e.to_string(),
            path: Some(path.to_path_buf()),
            source: Some(e),
        })?;
        let file_size = file_meta.len();

        let file = std::fs::File::open(path).map_err(|e| ImageError::Io {
            message: e.to_string(),
            path: Some(path.to_path_buf()),
            source: Some(e),
        })?;

        let reader = std::io::BufReader::new(file);
        let decoder = image::ImageReader::with_format(reader, format.to_image_format());
        let img = decoder.decode().map_err(|e| ImageError::Decode {
            message: e.to_string(),
            path: Some(path.to_path_buf()),
        })?;

        Ok(Self::from_dynamic_image(&img, format, file_size))
    }

    /// Total number of pixels (width * height).
    pub fn pixel_count(&self) -> u64 {
        u64::from(self.width) * u64::from(self.height)
    }

    /// Approximate memory for an RGBA version (width * height * 4).
    pub fn rgba_byte_size(&self) -> u64 {
        self.pixel_count() * 4
    }

    /// Whether dimensions are within the allowed range.
    pub fn dimensions_valid(&self, max_dim: u32) -> bool {
        self.width > 0 && self.height > 0 && self.width <= max_dim && self.height <= max_dim
    }

    /// Aspect ratio (width / height).  Returns 0.0 if height is zero.
    pub fn aspect_ratio(&self) -> f64 {
        if self.height == 0 {
            0.0
        } else {
            f64::from(self.width) / f64::from(self.height)
        }
    }
}

impl std::fmt::Display for ImageMetadata {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(
            f,
            "{}x{} {} ({} bytes)",
            self.width, self.height, self.format, self.file_size
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn make_metadata(width: u32, height: u32) -> ImageMetadata {
        ImageMetadata::new(
            width,
            height,
            ImageFormat::Png,
            ColorSpace::Rgba,
            true,
            1024,
        )
    }

    // -- Construction --

    #[test]
    fn metadata_new() {
        let m = ImageMetadata::new(100, 200, ImageFormat::Jpeg, ColorSpace::Rgb, false, 5000);
        assert_eq!(m.width, 100);
        assert_eq!(m.height, 200);
        assert_eq!(m.format, ImageFormat::Jpeg);
        assert_eq!(m.color_space, ColorSpace::Rgb);
        assert!(!m.has_alpha);
        assert_eq!(m.file_size, 5000);
    }

    // -- pixel_count --

    #[test]
    fn pixel_count_basic() {
        assert_eq!(make_metadata(100, 200).pixel_count(), 20_000);
    }

    #[test]
    fn pixel_count_zero_dimension() {
        assert_eq!(make_metadata(0, 100).pixel_count(), 0);
    }

    #[test]
    fn pixel_count_large() {
        assert_eq!(make_metadata(3840, 2160).pixel_count(), 8_294_400);
    }

    // -- rgba_byte_size --

    #[test]
    fn rgba_byte_size_basic() {
        assert_eq!(make_metadata(100, 100).rgba_byte_size(), 40_000);
    }

    #[test]
    fn rgba_byte_size_1080p() {
        let m = make_metadata(1920, 1080);
        assert_eq!(m.rgba_byte_size(), 1920 * 1080 * 4);
    }

    // -- dimensions_valid --

    #[test]
    fn dimensions_valid_normal() {
        assert!(make_metadata(1920, 1080).dimensions_valid(10000));
    }

    #[test]
    fn dimensions_valid_exact_max() {
        assert!(make_metadata(10000, 10000).dimensions_valid(10000));
    }

    #[test]
    fn dimensions_valid_zero_width() {
        assert!(!make_metadata(0, 100).dimensions_valid(10000));
    }

    #[test]
    fn dimensions_valid_zero_height() {
        assert!(!make_metadata(100, 0).dimensions_valid(10000));
    }

    #[test]
    fn dimensions_valid_exceeds_max() {
        assert!(!make_metadata(20000, 100).dimensions_valid(10000));
    }

    // -- aspect_ratio --

    #[test]
    fn aspect_ratio_16_9() {
        let ratio = make_metadata(1920, 1080).aspect_ratio();
        assert!((ratio - 16.0 / 9.0).abs() < 0.001);
    }

    #[test]
    fn aspect_ratio_square() {
        let ratio = make_metadata(500, 500).aspect_ratio();
        assert!((ratio - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn aspect_ratio_zero_height() {
        assert_eq!(make_metadata(100, 0).aspect_ratio(), 0.0);
    }

    // -- Display --

    #[test]
    fn display_metadata() {
        let s = make_metadata(800, 600).to_string();
        assert!(s.contains("800x600"));
        assert!(s.contains("PNG"));
        assert!(s.contains("1024"));
    }

    // -- Serialization --

    #[test]
    fn metadata_serde_roundtrip() {
        let m = make_metadata(1920, 1080);
        let json = serde_json::to_string(&m).unwrap();
        let parsed: ImageMetadata = serde_json::from_str(&json).unwrap();
        assert_eq!(m, parsed);
    }

    #[test]
    fn metadata_json_compact() {
        let json = serde_json::to_string(&make_metadata(100, 200)).unwrap();
        assert!(!json.contains('\n'));
        assert!(!json.contains('\r'));
    }

    #[test]
    fn metadata_from_json() {
        let json = r#"{"width":640,"height":480,"format":"Png","color_space":"Rgba","has_alpha":true,"file_size":500}"#;
        let m: ImageMetadata = serde_json::from_str(json).unwrap();
        assert_eq!(m.width, 640);
        assert_eq!(m.height, 480);
    }

    // -- from_dynamic_image --

    #[test]
    fn from_dynamic_image_rgba() {
        let img = image::DynamicImage::ImageRgba8(image::RgbaImage::new(100, 50));
        let m = ImageMetadata::from_dynamic_image(&img, ImageFormat::Png, 4096);
        assert_eq!(m.width, 100);
        assert_eq!(m.height, 50);
        assert_eq!(m.format, ImageFormat::Png);
        assert_eq!(m.color_space, ColorSpace::Rgba);
        assert!(m.has_alpha);
        assert_eq!(m.file_size, 4096);
    }

    #[test]
    fn from_dynamic_image_rgb() {
        let img = image::DynamicImage::ImageRgb8(image::RgbImage::new(200, 100));
        let m = ImageMetadata::from_dynamic_image(&img, ImageFormat::Jpeg, 8000);
        assert_eq!(m.color_space, ColorSpace::Rgb);
        assert!(!m.has_alpha);
    }

    #[test]
    fn from_dynamic_image_luma() {
        let img = image::DynamicImage::ImageLuma8(image::GrayImage::new(50, 50));
        let m = ImageMetadata::from_dynamic_image(&img, ImageFormat::Tiff, 2500);
        assert_eq!(m.color_space, ColorSpace::Luma);
        assert!(!m.has_alpha);
    }

    #[test]
    fn from_dynamic_image_luma_a() {
        let img = image::DynamicImage::ImageLumaA8(image::GrayAlphaImage::new(80, 60));
        let m = ImageMetadata::from_dynamic_image(&img, ImageFormat::Png, 20000);
        assert_eq!(m.color_space, ColorSpace::LumaAlpha);
        assert!(m.has_alpha);
    }

    // -- from_file --

    #[test]
    fn from_file_valid_png() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("test.png");
        let img = image::DynamicImage::ImageRgba8(image::RgbaImage::new(10, 10));
        img.write_to(
            &mut std::fs::File::create(&path).unwrap(),
            image::ImageFormat::Png,
        )
        .unwrap();
        let m = ImageMetadata::from_file(&path, ImageFormat::Png).unwrap();
        assert_eq!(m.width, 10);
        assert_eq!(m.height, 10);
        assert_eq!(m.format, ImageFormat::Png);
        assert!(m.file_size > 0);
    }

    #[test]
    fn from_file_nonexistent() {
        let result =
            ImageMetadata::from_file(Path::new("/nonexistent/image.png"), ImageFormat::Png);
        assert!(result.is_err());
    }

    #[test]
    fn from_file_not_an_image() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("not_image.png");
        std::fs::write(&path, b"this is not a PNG file").unwrap();
        let result = ImageMetadata::from_file(&path, ImageFormat::Png);
        assert!(result.is_err());
    }

    // -- Architecture --

    #[test]
    fn no_unsafe_in_metadata_module() {
        let source = include_str!("metadata.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("unsafe "), "no unsafe in production code");
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("metadata.rs");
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
                "line {}: unwrap() in production: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("metadata.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("println!"), "no println! in production code");
    }
}
