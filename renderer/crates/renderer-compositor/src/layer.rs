//! Composition layers — individual visual elements to composite.
//!
//! A [`Layer`] represents a single visual element (image, text,
//! effect result) that will be composited onto the canvas. Each
//! layer carries its own pixel data, transform, blend mode,
//! opacity, z-order, and optional asset reference.
//!
//! Layers are ordered by `z_order` before compositing. When
//! z-order values are equal, the original insertion order is
//! preserved (deterministic — no `HashMap` iteration).

use serde::{Deserialize, Serialize};

use crate::blend::BlendMode;
use crate::canvas::Canvas;

/// A single compositing layer.
///
/// Each layer contains pre-rendered RGBA pixel data at the output
/// resolution, along with compositing metadata (blend mode, opacity,
/// z-order).
///
/// # Examples
///
/// ```rust
/// use renderer_compositor::layer::Layer;
/// use renderer_compositor::blend::BlendMode;
///
/// let mut layer = Layer::new("bg", 100, 100);
/// layer.set_blend_mode(BlendMode::Multiply);
/// layer.set_z_order(5);
/// assert_eq!(layer.asset_id(), "bg");
/// assert_eq!(layer.z_order(), 5);
/// ```
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Layer {
    /// Unique identifier for this layer (typically the asset_id).
    asset_id: String,

    /// The pixel data for this layer (RGBA8, row-major).
    pixels: Vec<u8>,

    /// Width of the pixel data in pixels.
    width: u32,

    /// Height of the pixel data in pixels.
    height: u32,

    /// Blend mode to use when compositing this layer onto the canvas.
    blend_mode: BlendMode,

    /// Per-layer opacity in `[0.0, 1.0]`. 1.0 = fully opaque.
    opacity: f64,

    /// Z-order for compositing. Higher values are drawn on top.
    /// When equal, insertion order is preserved.
    z_order: u32,

    /// Horizontal offset (in pixels) from the canvas origin.
    offset_x: i32,

    /// Vertical offset (in pixels) from the canvas origin.
    offset_y: i32,

    /// Whether this layer is visible (skipped during compositing if false).
    visible: bool,
}

impl Layer {
    /// Creates a new layer with a solid transparent background.
    pub fn new(asset_id: &str, width: u32, height: u32) -> Self {
        Self {
            asset_id: asset_id.to_owned(),
            pixels: vec![0u8; (width as usize * height as usize * 4).max(4)],
            width,
            height,
            blend_mode: BlendMode::default(),
            opacity: 1.0,
            z_order: 0,
            offset_x: 0,
            offset_y: 0,
            visible: true,
        }
    }

    /// Creates a layer from existing pixel data.
    ///
    /// # Panics
    ///
    /// Panics if `pixels.len() != width * height * 4`.
    pub fn from_pixels(asset_id: &str, width: u32, height: u32, pixels: Vec<u8>) -> Self {
        assert_eq!(
            pixels.len(),
            width as usize * height as usize * 4,
            "Pixel buffer length mismatch: expected {} bytes, got {}",
            width as usize * height as usize * 4,
            pixels.len()
        );
        Self {
            asset_id: asset_id.to_owned(),
            pixels,
            width,
            height,
            blend_mode: BlendMode::default(),
            opacity: 1.0,
            z_order: 0,
            offset_x: 0,
            offset_y: 0,
            visible: true,
        }
    }

    /// Creates a layer from a Canvas.
    pub fn from_canvas(asset_id: &str, canvas: &Canvas) -> Self {
        Self::from_pixels(
            asset_id,
            canvas.width(),
            canvas.height(),
            canvas.pixels().to_vec(),
        )
    }

    /// Returns the asset identifier.
    pub fn asset_id(&self) -> &str {
        &self.asset_id
    }

    /// Returns the layer width in pixels.
    pub fn width(&self) -> u32 {
        self.width
    }

    /// Returns the layer height in pixels.
    pub fn height(&self) -> u32 {
        self.height
    }

    /// Sets a single pixel at `(x, y)`.
    ///
    /// Coordinates are 0-based from the top-left corner.
    /// Does nothing if coordinates are out of bounds.
    pub fn set_pixel(&mut self, x: u32, y: u32, color: [u8; 4]) {
        if x < self.width && y < self.height {
            let idx = ((y as usize) * (self.width as usize) + (x as usize)) * 4;
            self.pixels[idx] = color[0];
            self.pixels[idx + 1] = color[1];
            self.pixels[idx + 2] = color[2];
            self.pixels[idx + 3] = color[3];
        }
    }

    /// Returns the RGBA color of a pixel at `(x, y)`.
    ///
    /// Returns `[0, 0, 0, 0]` if coordinates are out of bounds.
    pub fn get_pixel(&self, x: u32, y: u32) -> [u8; 4] {
        if x < self.width && y < self.height {
            let idx = ((y as usize) * (self.width as usize) + (x as usize)) * 4;
            [
                self.pixels[idx],
                self.pixels[idx + 1],
                self.pixels[idx + 2],
                self.pixels[idx + 3],
            ]
        } else {
            [0, 0, 0, 0]
        }
    }

    /// Returns an immutable reference to the pixel data.
    pub fn pixels(&self) -> &[u8] {
        &self.pixels
    }

    /// Returns a mutable reference to the pixel data.
    pub fn pixels_mut(&mut self) -> &mut [u8] {
        &mut self.pixels
    }

    /// Consumes the layer and returns the pixel data.
    pub fn into_pixels(self) -> Vec<u8> {
        self.pixels
    }

    /// Returns the blend mode.
    pub fn blend_mode(&self) -> BlendMode {
        self.blend_mode
    }

    /// Sets the blend mode.
    pub fn set_blend_mode(&mut self, mode: BlendMode) {
        self.blend_mode = mode;
    }

    /// Returns the opacity.
    pub fn opacity(&self) -> f64 {
        self.opacity
    }

    /// Sets the opacity (clamped to `[0.0, 1.0]`).
    pub fn set_opacity(&mut self, opacity: f64) {
        self.opacity = opacity.clamp(0.0, 1.0);
    }

    /// Returns the z-order.
    pub fn z_order(&self) -> u32 {
        self.z_order
    }

    /// Sets the z-order.
    pub fn set_z_order(&mut self, z: u32) {
        self.z_order = z;
    }

    /// Returns the pixel offset `(offset_x, offset_y)`.
    pub fn offset(&self) -> (i32, i32) {
        (self.offset_x, self.offset_y)
    }

    /// Sets the pixel offset from canvas origin.
    pub fn set_offset(&mut self, x: i32, y: i32) {
        self.offset_x = x;
        self.offset_y = y;
    }

    /// Returns whether the layer is visible.
    pub fn visible(&self) -> bool {
        self.visible
    }

    /// Sets the layer visibility.
    pub fn set_visible(&mut self, visible: bool) {
        self.visible = visible;
    }

    /// Applies the layer's opacity to all pixel alpha values in-place.
    ///
    /// Multiplies each pixel's alpha channel by the layer opacity.
    pub fn apply_opacity_in_place(&mut self) {
        let opacity = self.opacity;
        if (opacity - 1.0).abs() < f64::EPSILON {
            return;
        }
        for pixel in self.pixels.chunks_exact_mut(4) {
            let a = pixel[3] as f64 * opacity;
            pixel[3] = a.round().clamp(0.0, 255.0) as u32 as u8;
        }
    }

    /// Sets all pixels to the given RGBA color.
    pub fn fill(&mut self, color: [u8; 4]) {
        for pixel in self.pixels.chunks_exact_mut(4) {
            pixel[0] = color[0];
            pixel[1] = color[1];
            pixel[2] = color[2];
            pixel[3] = color[3];
        }
    }
}

impl Default for Layer {
    fn default() -> Self {
        Self::new("", 1, 1)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // ------------------------------------------------------------------
    // Construction tests
    // ------------------------------------------------------------------

    #[test]
    fn layer_new() {
        let l = Layer::new("img1", 100, 50);
        assert_eq!(l.asset_id(), "img1");
        assert_eq!(l.width(), 100);
        assert_eq!(l.height(), 50);
        assert_eq!(l.pixels().len(), 100 * 50 * 4);
    }

    #[test]
    fn layer_default() {
        let l = Layer::default();
        assert_eq!(l.asset_id(), "");
        assert_eq!(l.width(), 1);
        assert_eq!(l.height(), 1);
    }

    #[test]
    fn layer_from_pixels() {
        let px = vec![42u8; 4 * 4 * 4]; // 4x4
        let l = Layer::from_pixels("test", 4, 4, px);
        assert_eq!(l.asset_id(), "test");
        assert_eq!(l.width(), 4);
        assert_eq!(l.height(), 4);
        assert_eq!(l.pixels()[0], 42);
    }

    #[test]
    #[should_panic(expected = "Pixel buffer length mismatch")]
    fn layer_from_pixels_wrong_length() {
        let px = vec![0u8; 10]; // Wrong size
        let _l = Layer::from_pixels("test", 4, 4, px);
    }

    #[test]
    fn layer_from_canvas() {
        let mut c = Canvas::new(3, 3);
        c.set_pixel(1, 1, [255, 128, 64, 200]);
        let l = Layer::from_canvas("from_canvas", &c);
        assert_eq!(l.asset_id(), "from_canvas");
        assert_eq!(l.width(), 3);
        assert_eq!(l.get_pixel(1, 1), [255, 128, 64, 200]);
    }

    // ------------------------------------------------------------------
    // Property access tests
    // ------------------------------------------------------------------

    #[test]
    fn layer_blend_mode_default() {
        let l = Layer::new("a", 1, 1);
        assert_eq!(l.blend_mode(), BlendMode::Normal);
    }

    #[test]
    fn layer_set_blend_mode() {
        let mut l = Layer::new("a", 1, 1);
        l.set_blend_mode(BlendMode::Screen);
        assert_eq!(l.blend_mode(), BlendMode::Screen);
    }

    #[test]
    fn layer_opacity_default() {
        let l = Layer::new("a", 1, 1);
        assert!((l.opacity() - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn layer_set_opacity() {
        let mut l = Layer::new("a", 1, 1);
        l.set_opacity(0.5);
        assert!((l.opacity() - 0.5).abs() < f64::EPSILON);
    }

    #[test]
    fn layer_set_opacity_clamped_high() {
        let mut l = Layer::new("a", 1, 1);
        l.set_opacity(2.0);
        assert!((l.opacity() - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn layer_set_opacity_clamped_low() {
        let mut l = Layer::new("a", 1, 1);
        l.set_opacity(-1.0);
        assert!((l.opacity() - 0.0).abs() < f64::EPSILON);
    }

    #[test]
    fn layer_z_order_default() {
        let l = Layer::new("a", 1, 1);
        assert_eq!(l.z_order(), 0);
    }

    #[test]
    fn layer_set_z_order() {
        let mut l = Layer::new("a", 1, 1);
        l.set_z_order(10);
        assert_eq!(l.z_order(), 10);
    }

    #[test]
    fn layer_offset_default() {
        let l = Layer::new("a", 1, 1);
        assert_eq!(l.offset(), (0, 0));
    }

    #[test]
    fn layer_set_offset() {
        let mut l = Layer::new("a", 1, 1);
        l.set_offset(-10, 20);
        assert_eq!(l.offset(), (-10, 20));
    }

    #[test]
    fn layer_visible_default() {
        let l = Layer::new("a", 1, 1);
        assert!(l.visible());
    }

    #[test]
    fn layer_set_visible() {
        let mut l = Layer::new("a", 1, 1);
        l.set_visible(false);
        assert!(!l.visible());
    }

    // ------------------------------------------------------------------
    // Pixel access tests
    // ------------------------------------------------------------------

    #[test]
    fn layer_set_get_pixel() {
        let mut l = Layer::new("a", 10, 10);
        l.set_pixel(5, 5, [100, 200, 50, 255]);
        assert_eq!(l.get_pixel(5, 5), [100, 200, 50, 255]);
    }

    #[test]
    fn layer_get_pixel_out_of_bounds() {
        let l = Layer::new("a", 5, 5);
        assert_eq!(l.get_pixel(5, 0), [0, 0, 0, 0]);
    }

    // ------------------------------------------------------------------
    // Pixel manipulation tests
    // ------------------------------------------------------------------

    #[test]
    fn layer_apply_opacity_in_place() {
        let mut l = Layer::new("a", 1, 1);
        l.set_pixel(0, 0, [255, 0, 0, 255]);
        l.set_opacity(0.5);
        l.apply_opacity_in_place();
        let px = l.get_pixel(0, 0);
        // Alpha should be ~128
        assert!(px[3] > 100 && px[3] < 150);
        // RGB should remain unchanged
        assert_eq!(px[0], 255);
        assert_eq!(px[1], 0);
        assert_eq!(px[2], 0);
    }

    #[test]
    fn layer_apply_opacity_full() {
        let mut l = Layer::new("a", 1, 1);
        l.set_pixel(0, 0, [255, 0, 0, 200]);
        l.set_opacity(1.0);
        l.apply_opacity_in_place();
        assert_eq!(l.get_pixel(0, 0)[3], 200);
    }

    #[test]
    fn layer_apply_opacity_zero() {
        let mut l = Layer::new("a", 1, 1);
        l.set_pixel(0, 0, [255, 0, 0, 200]);
        l.set_opacity(0.0);
        l.apply_opacity_in_place();
        assert_eq!(l.get_pixel(0, 0)[3], 0);
    }

    #[test]
    fn layer_fill() {
        let mut l = Layer::new("a", 3, 3);
        l.fill([100, 150, 200, 128]);
        for y in 0..3 {
            for x in 0..3 {
                assert_eq!(l.get_pixel(x, y), [100, 150, 200, 128]);
            }
        }
    }

    // ------------------------------------------------------------------
    // Pixel buffer access tests
    // ------------------------------------------------------------------

    #[test]
    fn layer_pixels_mut() {
        let mut l = Layer::new("a", 1, 1);
        let px = l.pixels_mut();
        px[0] = 42;
        assert_eq!(l.pixels()[0], 42);
    }

    #[test]
    fn layer_into_pixels() {
        let l = Layer::new("a", 2, 2);
        let px = l.into_pixels();
        assert_eq!(px.len(), 2 * 2 * 4);
    }

    // ------------------------------------------------------------------
    // Serialization tests
    // ------------------------------------------------------------------

    #[test]
    fn layer_serde_roundtrip() {
        let mut l = Layer::new("asset1", 10, 10);
        l.set_blend_mode(BlendMode::Multiply);
        l.set_opacity(0.7);
        l.set_z_order(3);
        l.set_offset(5, -2);
        l.set_visible(true);
        let json = serde_json::to_string(&l).unwrap();
        let parsed: Layer = serde_json::from_str(&json).unwrap();
        assert_eq!(l, parsed);
    }

    #[test]
    fn layer_serde_json_keys() {
        let l = Layer::new("x", 1, 1);
        let json = serde_json::to_string(&l).unwrap();
        assert!(json.contains("asset_id"));
        assert!(json.contains("blend_mode"));
        assert!(json.contains("z_order"));
    }

    // ------------------------------------------------------------------
    // Clone tests
    // ------------------------------------------------------------------

    #[test]
    fn layer_clone() {
        let mut l = Layer::new("a", 2, 2);
        l.set_pixel(0, 0, [42, 42, 42, 255]);
        let c = l.clone();
        assert_eq!(c.get_pixel(0, 0), [42, 42, 42, 255]);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("layer.rs");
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
                "layer.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("layer.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "layer.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_layer_module() {
        let source = include_str!("layer.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "layer.rs must not contain unsafe in production code"
        );
    }
}
