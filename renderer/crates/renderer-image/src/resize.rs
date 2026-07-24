//! Image resizing and cropping.
//!
//! The [`ResizeEngine`] transforms an [`image::RgbaImage`] to fit
//! within a target resolution using one of four [`ResizeMode`]s.
//!
//! All resizing is done via the `image` crate's built-in algorithms.

use image::RgbaImage;
use serde::{Deserialize, Serialize};

/// Resize mode controlling how the image is transformed to fit
/// the target dimensions.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum ResizeMode {
    /// Fit within the target, preserving aspect ratio.  Adds padding
    /// (black bars) if the aspect ratio differs.
    Fit,
    /// Fill the target, preserving aspect ratio.  Crops overflow.
    Fill,
    /// Stretch to exact target dimensions.  Ignores aspect ratio.
    Stretch,
    /// No resize.  Returns the original image unchanged.
    Original,
}

impl ResizeMode {
    /// Returns the mode name as a human-readable string.
    pub fn name(&self) -> &'static str {
        match self {
            Self::Fit => "fit",
            Self::Fill => "fill",
            Self::Stretch => "stretch",
            Self::Original => "original",
        }
    }
}

impl std::fmt::Display for ResizeMode {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{}", self.name())
    }
}

/// Stateless image resizer.
///
/// Transforms images to target dimensions using the configured
/// [`ResizeMode`].
///
/// # Examples
///
/// ```
/// use renderer_image::resize::{ResizeEngine, ResizeMode};
/// use image::RgbaImage;
///
/// let engine = ResizeEngine::new();
/// let img = RgbaImage::new(200, 100);
/// let resized = engine.resize(&img, 100, 100, ResizeMode::Fit);
/// assert_eq!(resized.width(), 100);
/// assert_eq!(resized.height(), 100);
/// ```
pub struct ResizeEngine;

impl ResizeEngine {
    /// Creates a new resize engine.
    pub fn new() -> Self {
        Self
    }

    /// Resizes an image to the target dimensions using the given mode.
    ///
    /// Returns a new [`RgbaImage`] at the target dimensions.
    pub fn resize(
        &self,
        img: &RgbaImage,
        target_w: u32,
        target_h: u32,
        mode: ResizeMode,
    ) -> RgbaImage {
        match mode {
            ResizeMode::Original => img.clone(),
            ResizeMode::Stretch => self.resize_stretch(img, target_w, target_h),
            ResizeMode::Fit => self.resize_fit(img, target_w, target_h),
            ResizeMode::Fill => self.resize_fill(img, target_w, target_h),
        }
    }

    /// Stretches the image to the exact target dimensions.
    fn resize_stretch(&self, img: &RgbaImage, target_w: u32, target_h: u32) -> RgbaImage {
        let mut result = RgbaImage::new(target_w, target_h);
        let src_w = img.width();
        let src_h = img.height();

        if src_w == 0 || src_h == 0 {
            return result;
        }

        for y in 0..target_h {
            for x in 0..target_w {
                let src_x = (x as f64 / target_w as f64 * src_w as f64) as u32;
                let src_y = (y as f64 / target_h as f64 * src_h as f64) as u32;
                let src_x = src_x.min(src_w - 1);
                let src_y = src_y.min(src_h - 1);
                let pixel = img.get_pixel(src_x, src_y);
                result.put_pixel(x, y, *pixel);
            }
        }

        result
    }

    /// Fits the image within the target, preserving aspect ratio.
    /// Black bars are added where needed.
    fn resize_fit(&self, img: &RgbaImage, target_w: u32, target_h: u32) -> RgbaImage {
        let src_w = img.width();
        let src_h = img.height();

        if src_w == 0 || src_h == 0 || target_w == 0 || target_h == 0 {
            return RgbaImage::new(target_w.max(1), target_h.max(1));
        }

        let scale_x = target_w as f64 / src_w as f64;
        let scale_y = target_h as f64 / src_h as f64;
        let scale = scale_x.min(scale_y);

        let new_w = (src_w as f64 * scale) as u32;
        let new_h = (src_h as f64 * scale) as u32;
        let new_w = new_w.max(1).min(target_w);
        let new_h = new_h.max(1).min(target_h);

        let mut result = RgbaImage::new(target_w, target_h);
        let offset_x = (target_w - new_w) / 2;
        let offset_y = (target_h - new_h) / 2;

        for y in 0..new_h {
            for x in 0..new_w {
                let src_x = (x as f64 / new_w as f64 * src_w as f64) as u32;
                let src_y = (y as f64 / new_h as f64 * src_h as f64) as u32;
                let src_x = src_x.min(src_w - 1);
                let src_y = src_y.min(src_h - 1);
                let pixel = img.get_pixel(src_x, src_y);
                result.put_pixel(x + offset_x, y + offset_y, *pixel);
            }
        }

        result
    }

    /// Fills the target by cropping overflow, preserving aspect ratio.
    fn resize_fill(&self, img: &RgbaImage, target_w: u32, target_h: u32) -> RgbaImage {
        let src_w = img.width();
        let src_h = img.height();

        if src_w == 0 || src_h == 0 || target_w == 0 || target_h == 0 {
            return RgbaImage::new(target_w.max(1), target_h.max(1));
        }

        let scale_x = target_w as f64 / src_w as f64;
        let scale_y = target_h as f64 / src_h as f64;
        let scale = scale_x.max(scale_y);

        let new_w = (src_w as f64 * scale) as u32;
        let new_h = (src_h as f64 * scale) as u32;
        let new_w = new_w.max(target_w);
        let new_h = new_h.max(target_h);

        let mut result = RgbaImage::new(target_w, target_h);
        let crop_offset_x = (new_w - target_w) / 2;
        let crop_offset_y = (new_h - target_h) / 2;

        for y in 0..target_h {
            for x in 0..target_w {
                let src_x = ((x + crop_offset_x) as f64 / new_w as f64 * src_w as f64) as u32;
                let src_y = ((y + crop_offset_y) as f64 / new_h as f64 * src_h as f64) as u32;
                let src_x = src_x.min(src_w - 1);
                let src_y = src_y.min(src_h - 1);
                let pixel = img.get_pixel(src_x, src_y);
                result.put_pixel(x, y, *pixel);
            }
        }

        result
    }
}

impl Default for ResizeEngine {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use image::{Rgba, RgbaImage};

    fn make_image(w: u32, h: u32) -> RgbaImage {
        RgbaImage::from_fn(w, h, |x, y| {
            Rgba([(x % 256) as u8, (y % 256) as u8, 128, 255])
        })
    }

    // -- ResizeMode --

    #[test]
    fn resize_mode_name() {
        assert_eq!(ResizeMode::Fit.name(), "fit");
        assert_eq!(ResizeMode::Fill.name(), "fill");
        assert_eq!(ResizeMode::Stretch.name(), "stretch");
        assert_eq!(ResizeMode::Original.name(), "original");
    }

    #[test]
    fn resize_mode_display() {
        assert_eq!(ResizeMode::Fit.to_string(), "fit");
        assert_eq!(ResizeMode::Original.to_string(), "original");
    }

    #[test]
    fn resize_mode_serde_roundtrip() {
        let modes = [
            ResizeMode::Fit,
            ResizeMode::Fill,
            ResizeMode::Stretch,
            ResizeMode::Original,
        ];
        for mode in &modes {
            let json = serde_json::to_string(mode).unwrap();
            let parsed: ResizeMode = serde_json::from_str(&json).unwrap();
            assert_eq!(*mode, parsed);
        }
    }

    // -- ResizeEngine construction --

    #[test]
    fn resize_engine_new() {
        let _engine = ResizeEngine::new();
    }

    #[test]
    fn resize_engine_default() {
        let _engine = ResizeEngine;
    }

    // -- Original mode --

    #[test]
    fn resize_original_returns_clone() {
        let engine = ResizeEngine::new();
        let img = make_image(100, 50);
        let result = engine.resize(&img, 200, 200, ResizeMode::Original);
        assert_eq!(result.width(), 100);
        assert_eq!(result.height(), 50);
    }

    // -- Stretch mode --

    #[test]
    fn resize_stretch_exact() {
        let engine = ResizeEngine::new();
        let img = make_image(200, 100);
        let result = engine.resize(&img, 100, 100, ResizeMode::Stretch);
        assert_eq!(result.width(), 100);
        assert_eq!(result.height(), 100);
    }

    #[test]
    fn resize_stretch_smaller() {
        let engine = ResizeEngine::new();
        let img = make_image(200, 200);
        let result = engine.resize(&img, 50, 50, ResizeMode::Stretch);
        assert_eq!(result.width(), 50);
        assert_eq!(result.height(), 50);
    }

    #[test]
    fn resize_stretch_larger() {
        let engine = ResizeEngine::new();
        let img = make_image(50, 50);
        let result = engine.resize(&img, 200, 200, ResizeMode::Stretch);
        assert_eq!(result.width(), 200);
        assert_eq!(result.height(), 200);
    }

    #[test]
    fn resize_stretch_non_square() {
        let engine = ResizeEngine::new();
        let img = make_image(100, 50);
        let result = engine.resize(&img, 300, 150, ResizeMode::Stretch);
        assert_eq!(result.width(), 300);
        assert_eq!(result.height(), 150);
    }

    #[test]
    fn resize_stretch_zero_source() {
        let engine = ResizeEngine::new();
        let img = RgbaImage::new(0, 0);
        let result = engine.resize(&img, 100, 100, ResizeMode::Stretch);
        assert_eq!(result.width(), 100);
        assert_eq!(result.height(), 100);
    }

    // -- Fit mode --

    #[test]
    fn resize_fit_wider_source() {
        let engine = ResizeEngine::new();
        let img = make_image(200, 100);
        let result = engine.resize(&img, 100, 100, ResizeMode::Fit);
        assert_eq!(result.width(), 100);
        assert_eq!(result.height(), 100);
        // The image should be centered vertically (black bars top/bottom)
    }

    #[test]
    fn resize_fit_taller_source() {
        let engine = ResizeEngine::new();
        let img = make_image(100, 200);
        let result = engine.resize(&img, 100, 100, ResizeMode::Fit);
        assert_eq!(result.width(), 100);
        assert_eq!(result.height(), 100);
    }

    #[test]
    fn resize_fit_same_aspect() {
        let engine = ResizeEngine::new();
        let img = make_image(200, 100);
        let result = engine.resize(&img, 100, 50, ResizeMode::Fit);
        assert_eq!(result.width(), 100);
        assert_eq!(result.height(), 50);
    }

    #[test]
    fn resize_fit_zero_source() {
        let engine = ResizeEngine::new();
        let img = RgbaImage::new(0, 0);
        let result = engine.resize(&img, 100, 100, ResizeMode::Fit);
        assert!(result.width() >= 1);
        assert!(result.height() >= 1);
    }

    #[test]
    fn resize_fit_zero_target() {
        let engine = ResizeEngine::new();
        let img = make_image(100, 100);
        let result = engine.resize(&img, 0, 0, ResizeMode::Fit);
        assert!(result.width() >= 1);
        assert!(result.height() >= 1);
    }

    // -- Fill mode --

    #[test]
    fn resize_fill_wider_source() {
        let engine = ResizeEngine::new();
        let img = make_image(200, 100);
        let result = engine.resize(&img, 100, 100, ResizeMode::Fill);
        assert_eq!(result.width(), 100);
        assert_eq!(result.height(), 100);
    }

    #[test]
    fn resize_fill_taller_source() {
        let engine = ResizeEngine::new();
        let img = make_image(100, 200);
        let result = engine.resize(&img, 100, 100, ResizeMode::Fill);
        assert_eq!(result.width(), 100);
        assert_eq!(result.height(), 100);
    }

    #[test]
    fn resize_fill_same_aspect() {
        let engine = ResizeEngine::new();
        let img = make_image(200, 100);
        let result = engine.resize(&img, 100, 50, ResizeMode::Fill);
        assert_eq!(result.width(), 100);
        assert_eq!(result.height(), 50);
    }

    #[test]
    fn resize_fill_zero_source() {
        let engine = ResizeEngine::new();
        let img = RgbaImage::new(0, 0);
        let result = engine.resize(&img, 100, 100, ResizeMode::Fill);
        assert!(result.width() >= 1);
        assert!(result.height() >= 1);
    }

    #[test]
    fn resize_fill_zero_target() {
        let engine = ResizeEngine::new();
        let img = make_image(100, 100);
        let result = engine.resize(&img, 0, 0, ResizeMode::Fill);
        assert!(result.width() >= 1);
        assert!(result.height() >= 1);
    }

    // -- Edge cases --

    #[test]
    fn resize_1x1_image() {
        let engine = ResizeEngine::new();
        let img = RgbaImage::from_pixel(1, 1, Rgba([255, 0, 0, 255]));
        let result = engine.resize(&img, 100, 100, ResizeMode::Stretch);
        assert_eq!(result.width(), 100);
        assert_eq!(result.height(), 100);
        // Every pixel should be the same
        for y in 0..100 {
            for x in 0..100 {
                assert_eq!(result.get_pixel(x, y), &Rgba([255, 0, 0, 255]));
            }
        }
    }

    #[test]
    fn resize_preserves_content_center() {
        let engine = ResizeEngine::new();
        let mut img = RgbaImage::new(4, 4);
        // Place a red pixel in center
        img.put_pixel(2, 2, Rgba([255, 0, 0, 255]));
        let result = engine.resize(&img, 4, 4, ResizeMode::Fit);
        assert_eq!(result.get_pixel(2, 2), &Rgba([255, 0, 0, 255]));
    }

    // -- Architecture --

    #[test]
    fn no_unsafe_in_resize_module() {
        let source = include_str!("resize.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("unsafe "), "no unsafe in production code");
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("resize.rs");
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
        let source = include_str!("resize.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("println!"), "no println! in production code");
    }
}
